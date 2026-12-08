"""The compound structure table of the curated BGC reference tables (T597; board decision 68, D-C3 and D-C4; ``docs/data_dictionary.md`` section 15.J).

``compounds.tsv`` has one row per distinct compound name MIBiG (active and retired fungal entries) and FunBGCs record, with the structure
the best source gives (``mibig`` > ``mibig_retired`` > ``pubchem_cid`` > ``pubchem_name`` > ``none`` and a reason) and ``compound_conflicts.tsv``
lists where two sources' structures of one compound disagree.

Nothing here opens the network. PubChem is a stand-in for the NETWORK only: the real client (:class:`~funsuite_bgc_np.curated_bgc.pubchem.PubchemClient`)
reads real PUG-REST answers recorded on 2026-10-30 (``tests/fixtures/curated_bgc/pubchem/``, made by ``record_pubchem.py``). MIBiG's structures are the
real ones of the T491 fixture (gliotoxin, the fumiquinazolines, omphalotin) or are quoted from MIBiG 5.0rc1 where the test names the entry.
"""

from __future__ import annotations

import json
import threading
import urllib.error

import pytest

from funsuite_bgc_np.curated_bgc import compounds as cm
from funsuite_bgc_np.curated_bgc import pubchem as pc
from funsuite_bgc_np.curated_bgc import records
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

import curated_bgc_testkit as kit

#: MIBiG 5.0rc1's own SMILES, quoted: BGC0003307 (gliotoxin; its stereochemistry differs from PubChem CID 6223 at one centre), BGC0001398 (phomopsin
#: A stored as C18H24O5), BGC0000039 (compactin as an opened lactone) and BGC0000342 (enniatin).
GLIOTOXIN_MIBIG = "CN1C(=O)[C@]23CC4=CC=C[C@@H]([C@@H]4N2C(=O)[C@]1(SS3)CO)O"
PHOMOPSIN_MIBIG = "CCC1CCCCC(=O)C2=C(O1)C=C(C=C2CC(=O)OCC)O"
COMPACTIN_MIBIG = "CC[C@H](C)C(=O)O[C@H]1CCC=C2C=C[C@H](C)[C@H](CC[C@@H](O)C[C@@H](O)CC(O)=O)[C@@H]12"
ENNIATIN_MIBIG = "CCCC[C@H]1C(=O)O[C@@H](C(=O)N([C@H](C(=O)O[C@@H](C(=O)N([C@H](C(=O)O[C@@H](C(=O)N1C)C(C)C)C(C)CC)C)C(C)C)C(C)C)C)C(C)C"
GLIOTOXIN_PUBCHEM_KEY = "FIVPIPIDMRVLAY-RBJBARPLSA-N"
GLIOTOXIN_MIBIG_KEY = "FIVPIPIDMRVLAY-HIAZDOBYSA-N"


def lookup(opener: kit.RecordedPubchem | None = None):
    """A ``Lookup`` over the real client and the recorded answers (each request asked once, as the build does through the cache)."""
    client = kit.recorded_client(opener)
    return lambda request: client.fetch(request)


def build(entries, clusters, *, crosswalk=(), rules=None, synonyms=None, opener=None):
    opener = opener or kit.RecordedPubchem()
    rules = rules or cm.NameRules.load()
    synonyms = synonyms or cm.SynonymTable.load()
    return cm.build_compounds(entries, clusters, list(crosswalk), lookup(opener), rules, synonyms), opener


def by_key(tables) -> dict[str, records.CuratedCompound]:
    return {compound.compound_key: compound for compound in tables.compounds}


# --------------------------------------------------------------------------------------------------------------------
# Names


class TestNames:
    def test_a_name_is_normalised_for_the_table_and_for_pubchem(self):
        assert cm.display_name("  chaetochromin A ") == "chaetochromin A"  # a four-per-em space of the source
        assert cm.display_name("5–hydroxy−X") == "5-hydroxy-X"  # en dash and minus sign
        assert cm.display_name("4′-oxo") == "4'-oxo"
        assert cm.display_name("ﬁne") == "fine"  # NFKC: the ligature

    def test_the_key_is_case_folded_so_two_spellings_are_one_compound(self):
        assert cm.name_key("Gliotoxin") == cm.name_key("gliotoxin") == "gliotoxin"
        assert cm.name_key("Aflatoxin  B1") == "aflatoxin b1"

    def test_the_helpers_are_public(self):
        from funsuite_bgc_np import curated_bgc as cb

        assert cb.name_key is cm.name_key and cb.display_name is cm.display_name


# --------------------------------------------------------------------------------------------------------------------
# The name rules and the PI's synonym table


class TestNameRules:
    def test_the_file_is_versioned_and_reviewed(self):
        rules = cm.NameRules.load()
        assert rules.version == "1" and rules.curation_status == "reviewed" and len(rules.sha256) == 64
        assert [rule.id for rule in rules.rules] == [
            "sequence_record_title", "placeholder_name", "slash_separated", "several_compounds", "polymer", "class_description", "family_plural", "family_name",
        ]

    def test_every_example_is_matched_by_its_own_rule_and_no_counter_example_is(self):
        rules = cm.NameRules.load()
        for rule in rules.rules:
            assert rule.examples and rule.counter_examples, rule.id
            for example in rule.examples:
                assert rules.match(example).id == rule.id, (rule.id, example)
            for counter in rule.counter_examples:
                assert rule.pattern.search(cm.display_name(counter)) is None, (rule.id, counter)

    @pytest.mark.parametrize(
        ("name", "rule"),
        [
            ("sphingofungins", "family_plural"),
            ("DHN-melanin", "polymer"),
            ("triacetylfusarinine C/hydroxyferricrocin", "slash_separated"),
            ("compound 3", "placeholder_name"),
            ("enniatin", "family_name"),
            ("aflatoxins", "family_plural"),
            ("Monascus pigment", "class_description"),
            ("trichothosporon A, trichothecrotocin J", "several_compounds"),
            ("Talaromyces islandicus genome assembly PIS, scaffold WF-38-12_scaffold00015, whole genome shotgun sequence", "sequence_record_title"),
        ],
    )
    def test_the_names_the_card_and_the_measurement_name(self, name, rule):
        assert cm.NameRules.load().match(name).id == rule

    @pytest.mark.parametrize(
        "name",
        [  # names PubChem resolved to the right compound: no rule may stop them (false positives would hide real structures)
            "gliotoxin", "Aflatoxin B1", "T-2 toxin", "HC-toxin", "cercosporin", "1,8-dihydroxynaphthalene", "ferrichrome", "fumiquinazoline D",
            "cyclo-(D-Phe-L-Phe-D-Ile-L-Val)", "2,4-dihydroxy-3-methyl-6-(2-oxoundecyl)benzaldehyde", "enniatin B", "Polyporic Acid", "21-β-H-hopane-3beta, 22-diol",
            "bisdethiobis(methylthio)gliotoxin", "Aspergillus", "ent-pimara-8(14),15-diene", "viridicatumtoxin", "physcion-10,10'-bianthrone",
        ],
    )
    def test_a_single_compound_is_never_stopped(self, name):
        assert cm.NameRules.load().match(name) is None

    def test_a_rule_has_a_pattern_or_a_list_of_names_and_ids_are_unique(self, tmp_path):
        both = tmp_path / "both.yaml"
        both.write_text('version: "1"\ncurated: x\ncuration_status: proposed\nrules:\n  - {id: a, description: d, pattern: x, names: [y]}\n', encoding="utf-8")
        with pytest.raises(ValueError, match="either a pattern or a list of names"):
            cm.NameRules.load(both)
        twice = tmp_path / "twice.yaml"
        twice.write_text('version: "1"\ncuration_status: proposed\nrules:\n  - {id: a, description: d, pattern: x}\n  - {id: a, description: d, names: [y]}\n', encoding="utf-8")
        with pytest.raises(ValueError, match="lists a rule id twice"):
            cm.NameRules.load(twice)

    def test_the_sha256_follows_the_file(self, tmp_path):
        copy = tmp_path / "rules.yaml"
        copy.write_bytes(cm.resource_path(cm.RULES_FILE).read_bytes())
        first = cm.NameRules.load(copy).sha256
        copy.write_bytes(copy.read_bytes() + b"\n# a comment\n")
        assert cm.NameRules.load(copy).sha256 != first


class TestSynonyms:
    def test_the_file_starts_with_tafc_and_is_proposed(self):
        table = cm.SynonymTable.load()
        row = table.get("Triacetylfusarinine  C")  # matched by key: case and spaces do not matter
        assert row is not None and row.pubchem_name == "TAFC" and row.pubchem_cid is None and row.curation_status == "approved"
        assert "C39H60N6O15" in row.note and "ferri-TAFC" in row.note  # the metal-free formula was asked for too, and the row says what its structure is
        assert "iron(III) complex" in row.note and len(table.sha256) == 64 and len(table.rows) == 1

    def write(self, tmp_path, *lines):
        path = tmp_path / "synonyms.tsv"
        path.write_text("# comment\n" + "\t".join(cm.SYNONYM_COLUMNS) + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
        return path

    def test_a_cid_or_a_name_is_required_and_a_cid_is_digits(self, tmp_path):
        with pytest.raises(ValueError, match="neither a PubChem name nor a CID"):
            cm.SynonymTable.load(self.write(tmp_path, "x\t\t\tn\tproposed"))
        with pytest.raises(ValueError, match="is not a CID"):
            cm.SynonymTable.load(self.write(tmp_path, "x\t\tCID1\tn\tproposed"))
        assert cm.SynonymTable.load(self.write(tmp_path, "x\t\t6223\tn\tapproved")).get("X").pubchem_cid == "6223"

    def test_a_name_twice_and_other_columns_are_refused(self, tmp_path):
        with pytest.raises(ValueError, match="lists 'X' twice"):
            cm.SynonymTable.load(self.write(tmp_path, "x\ta\t\tn\tproposed", "X\tb\t\tn\tproposed"))
        bad = tmp_path / "bad.tsv"
        bad.write_text("name\tother\nx\ty\n", encoding="utf-8")
        with pytest.raises(ValueError, match="does not have the columns"):
            cm.SynonymTable.load(bad)

    def test_the_plan_applies_a_synonym_before_the_rules(self, tmp_path):
        table = cm.SynonymTable.load(self.write(tmp_path, "sphingofungins\tsphingofungin B\t\tthe PI's answer\tproposed"))
        info = cm.NameInfo("sphingofungins")
        info.variants["sphingofungins"] += 1
        plan = cm.plan_name(info, cm.NameRules.load(), table)
        assert plan.via == "synonym_name" and plan.request == pc.PubchemRequest("name", "sphingofungin B") and plan.rule is None
        assert cm.plan_name(info, cm.NameRules.load(), cm.SynonymTable({}, "x")).via == "rule"

    def test_a_synonym_that_names_a_cid_fetches_the_cid(self, tmp_path):
        table = cm.SynonymTable.load(self.write(tmp_path, "gliotoxin x\t\t6223\tn\tproposed"))
        info = cm.NameInfo("gliotoxin x")
        info.variants["gliotoxin x"] += 1
        plan = cm.plan_name(info, cm.NameRules.load(), table)
        assert plan.via == "synonym_cid" and plan.request == pc.PubchemRequest("cid", "6223")


# --------------------------------------------------------------------------------------------------------------------
# Structures (RDKit)


class TestStructures:
    def test_rdkit_gives_the_formula_the_mass_and_the_inchikey_of_a_smiles(self):
        structure = cm.describe_structure("CN1C(=O)[C@]23CC4=CC=C[C@@H]([C@H]4N2C(=O)[C@]1(SS3)CO)O")  # PubChem's gliotoxin
        assert structure.formula == "C13H14N2O4S2" and structure.inchikey == GLIOTOXIN_PUBCHEM_KEY and structure.skeleton == "FIVPIPIDMRVLAY"
        assert structure.monoisotopic_mass == pytest.approx(326.0395, abs=1e-3) and structure.inchi.startswith("InChI=1S/C13H14N2O4S2/")
        assert structure.smiles == cm.describe_structure(structure.smiles).smiles  # canonical: describing it again changes nothing

    def test_a_fragment_a_garbage_string_and_nothing_are_not_compounds(self):
        for text, why in (("*CC(=O)O", "wildcard"), ("not-a-smiles", "cannot parse"), ("", "empty"), ("   ", "empty")):
            with pytest.raises(cm.StructureError, match=why):
                cm.describe_structure(text)

    def test_the_tanimoto_of_the_morgan_fingerprints_uses_the_defaults_table(self):
        assert TOOL_DEFAULTS["curated_bgc"]["compound_morgan_radius"] == 2 and TOOL_DEFAULTS["curated_bgc"]["compound_morgan_bits"] == 2048
        assert cm.morgan2_tanimoto("CCO", "CCO") == 1.0
        similar = cm.morgan2_tanimoto("CCCCO", "CCCO")
        assert 0 < cm.morgan2_tanimoto("CCO", "c1ccccc1C(=O)O") < similar < 1

    def test_the_versions_of_the_toolkit_are_recorded(self):
        versions = cm.rdkit_versions()
        assert set(versions) == {"rdkit", "inchi"} and all(versions.values())


# --------------------------------------------------------------------------------------------------------------------
# The PubChem client and cache


class TestThePubchemRequests:
    def test_the_url_asks_for_the_three_properties_and_quotes_the_name(self):
        request = pc.PubchemRequest("name", "fumagillin/pseurotin ε")
        assert request.url() == (
            "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/fumagillin%2Fpseurotin%20%CE%B5/property/InChIKey,SMILES,MolecularFormula/JSON"
        )
        assert pc.PROPERTIES == ("InChIKey", "SMILES", "MolecularFormula")
        assert pc.PubchemRequest("cid", "6223").url().endswith("/compound/cid/6223/property/InChIKey,SMILES,MolecularFormula/JSON")

    def test_a_request_is_one_file_named_by_its_content(self):
        assert pc.PubchemRequest("cid", "6223").filename() == "cid-6223.json"
        first, second = pc.PubchemRequest("name", "a").filename(), pc.PubchemRequest("name", "A").filename()
        assert first.startswith("name-") and first != second and len(first) == len("name-") + 64 + len(".json")
        with pytest.raises(ValueError, match="unknown PubChem request kind"):
            pc.PubchemRequest("smiles", "C")

    def test_the_recorded_answers_exist_for_the_tests_and_say_when_they_were_retrieved(self):
        cache = pc.PubchemCache(kit.PUBCHEM_FIXTURES)
        answers = cache.responses()
        assert len(answers) == 17 and {a.retrieved for a in answers} == {"2026-10-30"}
        gliotoxin = cache.get(pc.PubchemRequest("cid", "6223"))
        assert gliotoxin.found and gliotoxin.properties()[0]["InChIKey"] == GLIOTOXIN_PUBCHEM_KEY and gliotoxin.record()["properties"] == list(pc.PROPERTIES)
        missing = cache.get(kit.UNKNOWN_NAME)
        assert missing.http_status == 404 and missing.fault_code == "PUGREST.NotFound" and missing.properties() == []


class TestThePubchemCache:
    def test_a_response_is_written_and_read_back_byte_for_byte(self, tmp_path):
        cache = pc.PubchemCache(tmp_path / "pubchem")
        original = pc.PubchemCache(kit.PUBCHEM_FIXTURES).get(pc.PubchemRequest("cid", "6223"))
        path = cache.put(original)
        assert path.read_bytes() == (kit.PUBCHEM_FIXTURES / "cid-6223.json").read_bytes()  # the same text the recorder wrote
        assert cache.get(original.request) == original and cache.get(pc.PubchemRequest("cid", "1")) is None
        assert [p.name for p in cache.directory.iterdir()] == ["cid-6223.json"]  # no partial file is left

    def test_a_file_that_is_not_a_response_or_is_another_request_is_refused(self, tmp_path):
        cache = pc.PubchemCache(tmp_path)
        (tmp_path / "cid-1.json").write_text("not json", encoding="utf-8")
        with pytest.raises(pc.PubchemError, match="not a recorded PubChem response"):
            cache.get(pc.PubchemRequest("cid", "1"))
        other = pc.PubchemCache(kit.PUBCHEM_FIXTURES).get(pc.PubchemRequest("cid", "6223"))
        (tmp_path / "cid-2.json").write_text(pc.dump_record(other), encoding="utf-8")
        with pytest.raises(pc.PubchemError, match="records another request"):
            cache.get(pc.PubchemRequest("cid", "2"))

    def test_the_digest_names_the_answers_and_does_not_depend_on_their_order(self):
        answers = pc.PubchemCache(kit.PUBCHEM_FIXTURES).responses()
        digest = pc.cache_digest(answers)
        assert digest == pc.cache_digest(list(reversed(answers))) and len(digest) == 64
        changed = [pc.PubchemResponse(a.request, a.http_status, a.retrieved, a.body + " ") if i == 0 else a for i, a in enumerate(answers)]
        assert pc.cache_digest(changed) != digest


class TestThePubchemClient:
    def client(self, responses, **kwargs):
        """The client over a scripted opener: ``responses`` are answers or exceptions, one per call."""
        steps = list(responses)
        calls: list[str] = []
        clock = {"now": 0.0}
        sleeps: list[float] = []

        def opener(http_request, timeout=None):
            calls.append(http_request.full_url)
            step = steps.pop(0)
            if isinstance(step, Exception):
                raise step
            return step

        def sleep(seconds):
            sleeps.append(seconds)
            clock["now"] += seconds

        client = pc.PubchemClient(opener=opener, sleep=sleep, monotonic=lambda: clock["now"], **kwargs)
        return client, calls, sleeps

    @staticmethod
    def answer(status=200, body='{"PropertyTable": {"Properties": []}}', day="2026-10-30"):
        return kit._Answer(status, body, day)

    @staticmethod
    def http_error(code, body='{"Fault": {"Code": "PUGREST.NotFound"}}'):
        import io

        return urllib.error.HTTPError("u", code, "m", kit._Answer(code, body, "2026-10-29").headers, io.BytesIO(body.encode()))

    def test_requests_start_at_least_a_fifth_of_a_second_apart(self):
        client, calls, sleeps = self.client([self.answer(), self.answer(), self.answer()])
        for query in ("1", "2", "3"):
            client.fetch(pc.PubchemRequest("cid", query))
        assert pc.MIN_INTERVAL_S == 0.2 and len(calls) == 3 and sleeps == [0.2, 0.2] and client.requests == 3  # five requests a second at most

    def test_the_answer_carries_the_servers_date_and_the_body_as_received(self):
        client, _, _ = self.client([self.answer(body="BODY", day="2026-10-29")])
        response = client.fetch(pc.PubchemRequest("cid", "1"))
        assert (response.http_status, response.retrieved, response.body) == (200, "2026-10-29", "BODY")

    def test_a_busy_server_is_asked_again_and_the_wait_grows(self):
        client, calls, sleeps = self.client([self.http_error(503), self.http_error(504), self.answer()])
        assert client.fetch(pc.PubchemRequest("cid", "1")).found and len(calls) == 3
        assert [s for s in sleeps if s >= 1] == [2.0, 4.0]  # 2 s then 4 s between the attempts

    def test_a_server_that_stays_busy_is_an_error_not_a_missing_answer(self):
        client, calls, _ = self.client([self.http_error(503)] * 3, attempts=3)
        with pytest.raises(pc.PubchemError, match="did not answer .* after 3 attempts"):
            client.fetch(pc.PubchemRequest("cid", "1"))
        assert len(calls) == 3

    def test_a_network_error_is_retried_too(self):
        client, calls, _ = self.client([urllib.error.URLError("down"), TimeoutError("slow"), self.answer()])
        assert client.fetch(pc.PubchemRequest("cid", "1")).found and len(calls) == 3

    def test_a_404_and_a_400_are_answers_that_are_recorded_and_not_retried(self):
        client, calls, _ = self.client([self.http_error(404), self.http_error(400, '{"Fault": {"Code": "PUGREST.BadRequest"}}')])
        missing = client.fetch(pc.PubchemRequest("name", "nothing"))
        refused = client.fetch(pc.PubchemRequest("name", "a name PubChem refuses"))
        assert (missing.http_status, missing.fault_code, missing.retrieved) == (404, "PUGREST.NotFound", "2026-10-29") and len(calls) == 2
        assert (refused.http_status, refused.fault_code, refused.found) == (400, "PUGREST.BadRequest", False)

    def test_any_other_status_is_an_error(self):
        client, _, _ = self.client([self.http_error(403)])
        with pytest.raises(pc.PubchemError, match="PubChem answered 403"):
            client.fetch(pc.PubchemRequest("cid", "1"))

    def test_the_turns_are_handed_out_one_at_a_time_whatever_the_number_of_threads(self):
        client, calls, sleeps = self.client([self.answer()] * 8)
        threads = [threading.Thread(target=client.fetch, args=(pc.PubchemRequest("cid", str(i)),)) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert len(calls) == 8 and client.requests == 8 and len(sleeps) == 7 and all(s == 0.2 for s in sleeps)


class TestRetrieve:
    def requests(self):
        return [pc.PubchemRequest("cid", "6223"), pc.PubchemRequest("name", "Gliotoxin"), pc.PubchemRequest("name", "prelucilactaene A")]

    def test_what_the_cache_holds_is_not_asked_again_and_the_rest_is_recorded(self, tmp_path):
        cache = pc.PubchemCache(tmp_path / "pubchem")
        opener = kit.RecordedPubchem()
        first = pc.retrieve(self.requests(), cache, kit.recorded_client(opener))
        assert (first.sent, first.cached) == (3, 0) and len(opener.requests) == 3
        second = pc.retrieve(self.requests(), cache, kit.recorded_client(opener))
        assert (second.sent, second.cached) == (0, 3) and len(opener.requests) == 3  # nothing was asked
        assert sorted(p.name for p in cache.directory.iterdir()) == sorted(r.filename() for r in self.requests())

    def test_an_offline_rebuild_refuses_an_answer_it_lacks_and_says_what_to_run(self, tmp_path):
        cache = pc.PubchemCache(tmp_path / "pubchem")
        with pytest.raises(pc.PubchemError, match=r"3 PubChem response\(s\) are not in .* may not use the network.*funsuite setup --tools curated_bgc"):
            pc.retrieve(self.requests(), cache, None)
        pc.retrieve(self.requests(), cache, kit.recorded_client())
        assert pc.retrieve(self.requests(), cache, None).cached == 3  # all there: offline is fine

    def test_a_failure_stops_the_pass_and_keeps_the_answers_already_recorded(self, tmp_path):
        cache = pc.PubchemCache(tmp_path / "pubchem")
        opener = kit.RecordedPubchem(unknown_names_are_404=False)
        requests = [pc.PubchemRequest("cid", "6223"), pc.PubchemRequest("cid", "9980845"), pc.PubchemRequest("cid", "99999999")]  # the last is nobody's
        with pytest.raises(AssertionError, match="no recorded PubChem answer for cid '99999999'"):
            pc.retrieve(requests, cache, kit.recorded_client(opener), workers=1)
        assert cache.get(requests[0]) is not None and cache.get(requests[1]) is not None and cache.get(requests[2]) is None

    def test_progress_is_reported_every_hundred_and_at_the_end(self, tmp_path):
        cache = pc.PubchemCache(tmp_path / "pubchem")
        seen = []
        pc.retrieve(self.requests(), cache, kit.recorded_client(), progress=lambda done, total, sent: seen.append((done, total, sent)))
        assert seen == [(3, 3, 3)]


# --------------------------------------------------------------------------------------------------------------------
# What an answer says


class TestResolvingAnAnswer:
    def answer(self, kind, query):
        return pc.PubchemCache(kit.PUBCHEM_FIXTURES).get(pc.PubchemRequest(kind, query))

    def test_one_compound_is_a_structure_with_its_cid_and_pubchems_own_key(self):
        resolved = cm.resolve_response("pubchem_name", self.answer("name", "Gliotoxin"), "Gliotoxin")
        assert resolved.reason is None and resolved.cids == [6223] and resolved.notes == []
        claim = resolved.claim
        assert (claim.method, claim.cid, claim.accessions) == ("pubchem_name", 6223, ["pubchem:6223"])
        assert claim.structure.inchikey == claim.pubchem_inchikey == GLIOTOXIN_PUBCHEM_KEY and claim.pubchem_formula == claim.structure.formula == "C13H14N2O4S2"

    def test_a_name_pubchem_does_not_know_is_not_found(self):
        resolved = cm.resolve_response("pubchem_name", self.answer("name", "prelucilactaene A"), "prelucilactaene A")
        assert resolved.claim is None and resolved.reason == "not_found" and "knows no compound" in resolved.notes[0]

    def test_several_records_of_one_skeleton_are_resolved_to_the_first_and_the_others_are_noted(self):
        resolved = cm.resolve_response("pubchem_name", self.answer("name", "fusicoccin A"), "fusicoccin A")
        assert resolved.reason is None and len(resolved.cids) == 5 and resolved.claim.cid == resolved.cids[0]
        assert "5 stereoisomers" in resolved.notes[0] and f"the first, CID {resolved.cids[0]}, is kept" in resolved.notes[0]

    def test_a_name_with_several_skeletons_is_never_resolved(self):
        resolved = cm.resolve_response("pubchem_name", self.answer("name", "agnestin B"), "agnestin B")
        assert resolved.claim is None and resolved.reason == "ambiguous_skeleton" and len(resolved.cids) == 2
        assert "2 compounds with 2 skeletons" in resolved.notes[0]

    def test_a_name_pubchem_refuses_and_an_unreadable_structure_say_so(self):
        refused = pc.PubchemResponse(pc.PubchemRequest("name", "x"), 400, "2026-10-30", '{"Fault": {"Code": "PUGREST.BadRequest"}}')
        assert cm.resolve_response("pubchem_name", refused, "x").reason == "name_refused_by_pubchem"
        body = json.dumps({"PropertyTable": {"Properties": [{"CID": 7, "SMILES": "not-a-smiles", "InChIKey": "K", "MolecularFormula": "C"}]}})
        unreadable = cm.resolve_response("pubchem_name", pc.PubchemResponse(pc.PubchemRequest("name", "x"), 200, "2026-10-30", body), "x")
        assert unreadable.claim is None and unreadable.reason == "structure_not_readable" and "CID 7" in unreadable.notes[0]

    def test_an_answer_that_is_not_a_property_table_is_an_error(self):
        with pytest.raises(pc.PubchemError, match="not a PUG-REST property table"):
            cm.resolve_response("pubchem_name", pc.PubchemResponse(pc.PubchemRequest("name", "x"), 200, "2026-10-30", "{}"), "x")


# --------------------------------------------------------------------------------------------------------------------
# The table


class TestTheTable:
    def test_gliotoxin_has_mibigs_structure_and_pubchems_agrees_on_the_skeleton_not_the_stereochemistry(self):
        # The card expected FIVPIPIDMRVLAY-RBJBARPLSA-N from MIBiG BGC0003307 and no conflict. MIBiG 5.0rc1's own SMILES of BGC0003307 (and of the retired
        # BGC0000361) differs from PubChem CID 6223 at one stereocentre: its key is ...-HIAZDOBYSA-N. The table says so; it does not pick one silently.
        entries = [kit.mibig_entry("BGC0003307", [{"name": "Gliotoxin", "structure": GLIOTOXIN_MIBIG, "database_ids": ["npatlas:NPA017485", "pubchem:6223"]}])]
        tables, _ = build(entries, [kit.funbgcs_cluster("FBGC00058", "gliotoxin")])
        gliotoxin = by_key(tables)["gliotoxin"]
        assert gliotoxin.structure_source == "mibig" and gliotoxin.inchikey == GLIOTOXIN_MIBIG_KEY and gliotoxin.formula == "C13H14N2O4S2"
        assert gliotoxin.pubchem_cid == 6223 and gliotoxin.sources == ("funbgcs:FBGC00058", "mibig:BGC0003307") and gliotoxin.reason is None
        assert gliotoxin.database_ids == ("npatlas:NPA017485", "pubchem:6223") and gliotoxin.name == "Gliotoxin"
        assert gliotoxin.stereo_discrepancy is True and gliotoxin.structure_conflict is False
        rows = [row for row in tables.conflicts if row.compound_key == "gliotoxin"]
        assert [(r.other_source, r.other_accessions, r.agreement, r.skeleton_agree, r.formula_agree) for r in rows] == [
            ("pubchem_cid", ("pubchem:6223",), "same_skeleton", True, True),
            ("pubchem_name", ("pubchem:6223",), "same_skeleton", True, True),
        ]
        assert all(r.other_inchikey == GLIOTOXIN_PUBCHEM_KEY and r.chosen_inchikey == GLIOTOXIN_MIBIG_KEY and r.morgan2_tanimoto == 1.0 and not r.structure_conflict for r in rows)

    def test_gliotoxin_named_only_by_funbgcs_resolves_from_pubchem_by_name_with_no_conflict(self):
        tables, opener = build([], [kit.funbgcs_cluster("FBGC00058", "Gliotoxin")])
        gliotoxin = by_key(tables)["gliotoxin"]
        assert (gliotoxin.structure_source, gliotoxin.inchikey, gliotoxin.pubchem_cid) == ("pubchem_name", GLIOTOXIN_PUBCHEM_KEY, 6223)
        assert (gliotoxin.structure_conflict, gliotoxin.stereo_discrepancy, tables.conflicts) == (False, False, [])
        assert opener.requests == [pc.PubchemRequest("name", "Gliotoxin")]

    def test_phomopsin_a_is_in_the_conflict_table_with_both_formulae(self):
        entries = [kit.mibig_entry("BGC0001398", [{"name": "phomopsin A", "structure": PHOMOPSIN_MIBIG}])]
        tables, _ = build(entries, [kit.funbgcs_cluster("FBGC00493", "phomopsin A")])
        phomopsin = by_key(tables)["phomopsin a"]
        assert phomopsin.structure_source == "mibig" and phomopsin.formula == "C18H24O5" and phomopsin.structure_conflict is True
        (row,) = tables.conflicts
        assert (row.name, row.agreement, row.chosen_source, row.other_source) == ("phomopsin A", "different_structure", "mibig", "pubchem_name")
        assert (row.chosen_formula, row.other_formula, row.formula_agree, row.skeleton_agree) == ("C18H24O5", "C36H45ClN6O12", False, False)
        assert row.chosen_accessions == ("BGC0001398",) and row.other_accessions == ("pubchem:6438581",) and row.morgan2_tanimoto < 0.3 and row.structure_conflict

    def test_compactin_differs_from_pubchem_by_an_opened_lactone(self):
        entries = [kit.mibig_entry("BGC0000039", [{"name": "compactin", "structure": COMPACTIN_MIBIG, "database_ids": ["pubchem:64715"]}])]
        tables, _ = build(entries, [])
        assert {(r.other_source, r.agreement) for r in tables.conflicts} == {("pubchem_cid", "different_structure"), ("pubchem_name", "different_structure")}
        assert {(r.chosen_formula, r.other_formula) for r in tables.conflicts} == {("C23H36O6", "C23H34O5")}

    def test_a_cid_without_a_smiles_gives_the_structure_behind_the_cid_and_a_matching_name_adds_no_conflict(self):
        entries = [kit.mibig_entry("BGC0000039", [{"name": "compactin", "database_ids": ["pubchem:64715"]}])]
        tables, _ = build(entries, [])
        compactin = by_key(tables)["compactin"]
        assert (compactin.structure_source, compactin.pubchem_cid, compactin.formula, compactin.reason) == ("pubchem_cid", 64715, "C23H34O5", None)
        assert tables.conflicts == [] and compactin.structure_conflict is False  # PubChem by name agrees with PubChem by CID

    def test_a_retired_structure_is_used_only_when_no_active_entry_gives_one_and_its_disagreement_is_shown(self):
        active = kit.mibig_entry("BGC0003307", [{"name": "Gliotoxin", "structure": GLIOTOXIN_MIBIG}])
        retired = kit.mibig_entry("BGC0000361", [{"name": "gliotoxin", "structure": "CN1C(=O)[C@]23CC4=CC=C[C@@H]([C@H]4N2C(=O)[C@]1(SS3)CO)O"}], status="retired")
        tables, _ = build([active, retired], [])
        row = next(r for r in tables.conflicts if r.other_source == "mibig_retired")
        assert (row.agreement, row.chosen_accessions, row.other_accessions) == ("same_skeleton", ("BGC0003307",), ("BGC0000361",))
        only_retired, _ = build([retired], [])
        compound = by_key(only_retired)["gliotoxin"]
        assert compound.structure_source == "mibig_retired" and compound.sources == ("mibig_retired:BGC0000361",)

    def test_two_active_entries_that_disagree_are_both_shown_and_the_one_more_entries_give_is_kept(self):
        smiles_a, smiles_b = "CCO", "CCN"
        entries = [kit.mibig_entry(a, [{"name": "x", "structure": s}]) for a, s in (("BGC0000001", smiles_a), ("BGC0000002", smiles_b), ("BGC0000003", smiles_b))]
        tables, _ = build(entries, [])
        compound = by_key(tables)["x"]
        assert compound.smiles == "CCN" and compound.structure_conflict is True
        (row,) = [r for r in tables.conflicts if r.other_source == "mibig"]
        assert (row.chosen_accessions, row.other_accessions) == (("BGC0000002", "BGC0000003"), ("BGC0000001",))

    def test_a_name_that_is_no_identity_is_one_compound_per_entry_never_merged_across_entries(self):
        entries = [
            kit.mibig_entry("BGC0002165", [{"name": "compound 3", "structure": "CCO"}]),
            kit.mibig_entry("BGC0002290", [{"name": "compound 3", "structure": "c1ccccc1"}]),
            kit.mibig_entry("BGC0002300", [{"name": "sartorypyrones", "structure": "CCCC"}], status="retired"),
        ]
        tables, opener = build(entries, [kit.funbgcs_cluster("FBGC00001", "compound 3")])
        found = by_key(tables)
        assert sorted(found) == ["compound 3", "compound 3 [BGC0002165]", "compound 3 [BGC0002290]", "sartorypyrones [BGC0002300]"]
        assert (found["compound 3 [BGC0002165]"].smiles, found["compound 3 [BGC0002290]"].smiles) == ("CCO", "c1ccccc1")
        assert found["compound 3 [BGC0002165]"].structure_conflict is False and tables.conflicts == []  # not two claims on one compound
        assert found["compound 3"].structure_source == "none" and found["compound 3"].reason == "placeholder_name"  # FunBGCs: a name alone, no structure
        assert opener.requests == []
        from funsuite_bgc_np import curated_bgc as cb

        assert [c.compound_key for c in cb.compounds_of_entry(found, "BGC0002290")] == ["compound 3 [BGC0002290]"]
        assert [c.compound_key for c in cb.compounds_of_entry(found, "BGC0002300")] == ["sartorypyrones [BGC0002300]"]  # a retired entry's, found the same way

    def test_a_synonym_makes_a_name_an_identity_again(self, tmp_path):
        path = tmp_path / "synonyms.tsv"
        path.write_text("\t".join(cm.SYNONYM_COLUMNS) + "\ncompound 3\tGliotoxin\t\tthe PI says it is gliotoxin\tproposed\n", encoding="utf-8")
        entries = [kit.mibig_entry("BGC0002165", [{"name": "compound 3", "structure": "CCO"}])]
        assert cm.compound_key("compound 3", "BGC0002165", cm.NameRules.load(), cm.SynonymTable.load(path)) == "compound 3"
        assert cm.compound_key("compound 3", "BGC0002165", cm.NameRules.load(), cm.SynonymTable({}, "x")) == "compound 3 [BGC0002165]"
        assert cm.compound_key("Gliotoxin", "BGC0002165", cm.NameRules.load()) == "gliotoxin" and cm.compound_key("compound 3") == "compound 3"
        tables, _ = build(entries, [], synonyms=cm.SynonymTable.load(path))
        assert sorted(by_key(tables)) == ["compound 3"]

    def test_a_pending_entry_and_a_non_fungal_one_give_no_compound(self):
        entries = [
            kit.mibig_entry("BGC0003024", [{"name": "fumicicolin A", "structure": "CCO"}], status="pending"),
            kit.mibig_entry("BGC0000016", [{"name": "amphotericin B", "structure": "CCN"}], fungal=False),
        ]
        tables, opener = build(entries, [])
        assert tables.compounds == [] and opener.requests == []

    def test_a_family_a_polymer_and_a_slash_name_get_none_with_the_rule_as_the_reason_and_pubchem_is_not_asked(self):
        clusters = [kit.funbgcs_cluster("FBGC00001", "sphingofungins"), kit.funbgcs_cluster("FBGC00002", "DHN-melanin"), kit.funbgcs_cluster("FBGC00003", "fumagillin/pseurotin")]
        tables, opener = build([], clusters)
        found = by_key(tables)
        assert {k: (c.structure_source, c.reason) for k, c in found.items()} == {
            "sphingofungins": ("none", "family_plural"),
            "dhn-melanin": ("none", "polymer"),
            "fumagillin/pseurotin": ("none", "slash_separated"),
        }
        assert all(c.smiles is None and c.inchi is None and c.inchikey is None and c.formula is None and c.monoisotopic_mass is None for c in found.values())
        assert opener.requests == []

    def test_a_rule_never_hides_a_structure_mibig_curated(self):
        entries = [kit.mibig_entry("BGC0000342", [{"name": "enniatin", "structure": ENNIATIN_MIBIG, "database_ids": ["pubchem:16727692"]}], status="active")]
        asked: list[pc.PubchemRequest] = []

        def only_the_cid(request):
            asked.append(request)
            assert request.kind == "cid", "the name of a compound the rules stop must not be asked"
            return pc.PubchemResponse(request, 404, "2026-10-30", '{"Fault": {"Code": "PUGREST.NotFound"}}')

        tables = cm.build_compounds(entries, [], [], only_the_cid, cm.NameRules.load(), cm.SynonymTable.load())
        assert asked == [pc.PubchemRequest("cid", "16727692")]
        enniatin = by_key(tables)["enniatin [BGC0000342]"]  # a name a rule stops is no identity: the compound is the entry's own
        assert enniatin.structure_source == "mibig" and enniatin.formula == "C35H61N3O9" and enniatin.reason is None and enniatin.sources == ("mibig:BGC0000342",)

    def test_a_name_pubchem_does_not_know_and_an_ambiguous_one_have_their_own_reasons(self):
        clusters = [kit.funbgcs_cluster("FBGC00001", "prelucilactaene A"), kit.funbgcs_cluster("FBGC00002", "agnestin B")]
        found = by_key(build([], clusters)[0])
        assert (found["prelucilactaene a"].structure_source, found["prelucilactaene a"].reason) == ("none", "not_found")
        assert (found["agnestin b"].structure_source, found["agnestin b"].reason) == ("none", "ambiguous_skeleton") and "2 compounds with 2 skeletons" in found["agnestin b"].notes[0]

    def test_a_retired_entry_without_a_smiles_takes_pubchems_name_resolution(self):
        entries = [kit.mibig_entry("BGC0001613", [{"name": "harzianum B"}], status="retired")]
        compound = by_key(build(entries, [])[0])["harzianum b"]
        assert (compound.structure_source, compound.formula, compound.sources) == ("pubchem_name", "C23H28O6", ("mibig_retired:BGC0001613",))

    def test_the_synonym_table_supplies_a_name_pubchem_misses_and_says_so(self):
        tables, opener = build([], [kit.funbgcs_cluster("FBGC00375", "triacetylfusarinine C")])
        tafc = by_key(tables)["triacetylfusarinine c"]
        assert opener.requests == [pc.PubchemRequest("name", "TAFC")]  # asked under the PI's name, not the one the source writes
        assert (tafc.structure_source, tafc.name, tafc.formula, tafc.pubchem_cid) == ("pubchem_name", "triacetylfusarinine C", "C39H57FeN6O15", 139031507)
        assert any("asked as name 'TAFC' by the synonym table" in note and "iron(III) complex" in note for note in tafc.notes)
        assert tables.summary["synonym_rows_used"] == 1

    def test_several_stereoisomer_records_keep_the_first_and_say_so_in_the_notes(self):
        fusicoccin = by_key(build([], [kit.funbgcs_cluster("FBGC00001", "fusicoccin A")])[0])["fusicoccin a"]
        assert fusicoccin.structure_source == "pubchem_name" and any("5 stereoisomers" in note for note in fusicoccin.notes)

    def test_the_spellings_of_one_name_are_one_compound_and_mibigs_synonyms_are_kept(self):
        entries = [kit.mibig_entry("BGC0003307", [{"name": "Gliotoxin", "structure": GLIOTOXIN_MIBIG, "synonyms": ["Aspergillin", "gliotoxin"]}])]
        gliotoxin = by_key(build(entries, [kit.funbgcs_cluster("FBGC00058", "gliotoxin", "Gliotoxin ")])[0])["gliotoxin"]
        assert gliotoxin.name == "Gliotoxin" and gliotoxin.synonyms == ("Aspergillin",)  # the same name in other case is no synonym

    def test_the_table_is_the_same_rows_each_time_and_sorted(self):
        entries = [kit.mibig_entry("BGC0003307", [{"name": "Gliotoxin", "structure": GLIOTOXIN_MIBIG, "database_ids": ["pubchem:6223"]}])]
        clusters = [kit.funbgcs_cluster("FBGC00001", "prelucilactaene A"), kit.funbgcs_cluster("FBGC00002", "sphingofungins")]
        first, second = build(entries, clusters)[0], build(entries, list(reversed(clusters)))[0]
        assert [c.to_row() for c in first.compounds] == [c.to_row() for c in second.compounds] == sorted((c.to_row() for c in first.compounds), key=lambda r: r["compound_key"])
        assert [c.to_row() for c in first.conflicts] == [c.to_row() for c in second.conflicts]

    def test_the_requests_are_the_unruled_names_and_the_cids_mibig_records(self):
        entries = [kit.mibig_entry("BGC0003307", [{"name": "Gliotoxin", "structure": GLIOTOXIN_MIBIG, "database_ids": ["pubchem:6223", "pubchem:x", "npatlas:N"]}])]
        book = cm.collect_names(entries, [kit.funbgcs_cluster("FBGC00001", "sphingofungins"), kit.funbgcs_cluster("FBGC00002", "triacetylfusarinine C")])
        plans, requests = cm.plan_requests(book, cm.NameRules.load(), cm.SynonymTable.load())
        assert requests == [pc.PubchemRequest("cid", "6223"), pc.PubchemRequest("name", "Gliotoxin"), pc.PubchemRequest("name", "TAFC")]
        assert {k: p.via for k, p in plans.items()} == {"gliotoxin": "name", "sphingofungins": "rule", "triacetylfusarinine c": "synonym_name"}

    def test_a_smiles_rdkit_cannot_read_is_noted_and_the_compound_falls_to_the_next_source(self):
        entries = [kit.mibig_entry("BGC0000001", [{"name": "Gliotoxin", "structure": "*CC(=O)O"}])]
        tables, _ = build(entries, [])
        gliotoxin = by_key(tables)["gliotoxin"]
        assert gliotoxin.structure_source == "pubchem_name" and any("BGC0000001" in n and "wildcard" in n for n in gliotoxin.notes)
        assert tables.summary["mibig_compounds"]["mibig_smiles_not_read"] == 1


class TestTheNameValidation:
    def test_pubchems_answer_to_a_name_is_compared_with_mibigs_smiles_over_the_same_locus_pairs(self):
        entries = [
            kit.mibig_entry("BGC0003307", [{"name": "Gliotoxin", "structure": GLIOTOXIN_MIBIG}]),
            kit.mibig_entry("BGC0001398", [{"name": "phomopsin A", "structure": PHOMOPSIN_MIBIG}]),
            kit.mibig_entry("BGC0000342", [{"name": "enniatin", "structure": ENNIATIN_MIBIG}]),
            kit.mibig_entry("BGC0009999", [{"name": "prelucilactaene A", "structure": "CCO"}]),
            kit.mibig_entry("BGC0008888", [{"name": "fumiquinazoline C", "structure": "CCC"}]),
        ]
        clusters = [kit.funbgcs_cluster(f"FBGC0000{i}", name) for i, name in enumerate(["gliotoxin", "phomopsin A", "enniatin", "prelucilactaene A", "fumiquinazoline C", "Gliotoxin"], start=1)]

        def row(fbgc, entry, relation="same_locus"):
            return records.CrosswalkRow(fbgc, entry, "active", 1, relation, 3, 3, 3, 1.0, 1.0, 100.0)

        crosswalk = [row("FBGC00001", "BGC0003307"), row("FBGC00002", "BGC0001398"), row("FBGC00003", "BGC0000342"), row("FBGC00004", "BGC0009999"), row("FBGC00005", "BGC0008888"),
                     row("FBGC00006", "BGC0003307", "overlapping_locus")]  # not a same-locus pair: not counted
        tables, _ = build(entries, clusters, crosswalk=crosswalk)
        assert tables.summary["name_validation"] == {
            "relation": "same_locus", "name_field": "metabolite", "pairs": 5, "identical": 0, "same_skeleton": 1, "different": 2,  # phomopsin A, fumiquinazoline C (CCC)
            "not_resolved": 2, "not_resolved_by_reason": {"family_name": 1, "not_found": 1},  # enniatin (a name rule), prelucilactaene A (HTTP 404)
        }

    def test_the_summary_counts_the_compounds_the_sources_the_rules_and_the_conflicts(self):
        entries = [
            kit.mibig_entry("BGC0003307", [{"name": "Gliotoxin", "structure": GLIOTOXIN_MIBIG, "database_ids": ["pubchem:6223"]}]),
            kit.mibig_entry("BGC0001613", [{"name": "harzianum B"}], status="retired"),
        ]
        tables, _ = build(entries, [kit.funbgcs_cluster("FBGC00001", "sphingofungins"), kit.funbgcs_cluster("FBGC00002", "prelucilactaene A"), kit.funbgcs_cluster("FBGC00003", "gliotoxin")])
        summary = tables.summary
        assert summary["compounds"] == 4 and summary["by_structure_source"] == {"mibig": 1, "mibig_retired": 0, "pubchem_cid": 0, "pubchem_name": 1, "none": 2}
        assert summary["none_by_reason"] == {"family_plural": 1, "not_found": 1}
        assert (summary["with_structure_conflict"], summary["with_stereo_discrepancy"], summary["conflict_rows"]) == (0, 1, 2)
        assert summary["conflict_rows_by_agreement"] == {"different_structure": 0, "same_skeleton": 2} and summary["conflict_rows_by_other_source"] == {"pubchem_cid": 1, "pubchem_name": 1}
        assert summary["names"]["ruled_out_by_rule"] == {"family_plural": 1} and summary["names"]["asked_by_name"] == 3 and summary["names"]["funbgcs_only"] == 2
        assert summary["pubchem_inchikey_differs_from_rdkit"] == 0 and summary["pubchem_structures"] == 3  # PubChem's own InChIKey is RDKit's, for every structure used


# --------------------------------------------------------------------------------------------------------------------
# The files


class TestTheTables:
    def test_a_compound_and_a_conflict_round_trip_through_their_text(self, tmp_path):
        entries = [kit.mibig_entry("BGC0003307", [{"name": "Gliotoxin", "structure": GLIOTOXIN_MIBIG, "database_ids": ["pubchem:6223", "npatlas:NPA017485"], "synonyms": ["a, b"]}])]
        tables, _ = build(entries, [kit.funbgcs_cluster("FBGC00001", "sphingofungins")])
        compounds_text = records.table_text(records.COMPOUND_COLUMNS, (c.to_row() for c in tables.compounds))
        conflicts_text = records.table_text(records.CONFLICT_COLUMNS, (c.to_row() for c in tables.conflicts))
        (tmp_path / "compounds.tsv").write_text(compounds_text, encoding="utf-8")
        (tmp_path / "compound_conflicts.tsv").write_text(conflicts_text, encoding="utf-8")
        assert cm.read_compounds(tmp_path / "compounds.tsv") == tables.compounds and cm.read_conflicts(tmp_path / "compound_conflicts.tsv") == tables.conflicts
        assert compounds_text.splitlines()[0].split("\t") == list(records.COMPOUND_COLUMNS) and len(conflicts_text.splitlines()) == 1 + len(tables.conflicts) == 3
        none = by_key(tables)["sphingofungins"]
        assert none.has_structure is False and none.skeleton is None and by_key(tables)["gliotoxin"].skeleton == "FIVPIPIDMRVLAY"

    def test_a_cell_cannot_hold_a_tab_or_a_line_break(self):
        with pytest.raises(ValueError, match="holds a tab or a line break"):
            records.CuratedCompound("k", "a\tb").to_row()
        with pytest.raises(ValueError, match="holds a tab or a line break"):
            records.CuratedCompound("k", "a\nb").to_row()
        assert "\\n" in records.CuratedCompound("k", "ok", notes=("two\nlines",)).to_row()["notes"]  # a JSON list escapes a line break: the cell stays one line

    def test_a_table_with_other_columns_is_refused(self, tmp_path):
        path = tmp_path / "compounds.tsv"
        path.write_text("compound_key\tname\nx\ty\n", encoding="utf-8")
        with pytest.raises(ValueError, match="does not have the columns"):
            cm.read_compounds(path)

    def test_the_vocabulary_is_in_the_order_the_decision_gives(self):
        assert records.STRUCTURE_SOURCES == ("mibig", "mibig_retired", "pubchem_cid", "pubchem_name", "none")
        assert records.AGREEMENTS == ("same_skeleton", "different_structure")
