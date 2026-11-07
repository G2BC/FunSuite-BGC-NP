"""T462 (audit C19, board decision 57): ClassyFire's mirror answers the entity of the structure WITHOUT its stereochemistry for a stereo InChIKey.

The client accepts that answer, flagged: ``matched_on`` is ``stereo_free_inchikey`` and the record keeps both keys. The tests replay the real bodies
the services answered on 2026-10-28 (``tests/fixtures/classyfire/``) for two of the four structures of the Af293 run of the audit, through a scripted
transport (no network, no RDKit in the injected-key tests; the RDKit-key tests use the root env's RDKit).
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest
from test_chemical_classification import (
    CF_JSON,
    ORIGIN_MISS,
    QUERIES_URL,
    FakeCfTransport,
    cf_url,
    mirror_miss,
)

from funsuite_bgc_np.chemical_classification import ChemicalClassifier
from funsuite_bgc_np.classyfire import (
    DEFAULT_ENDPOINT as CF_ORIGIN,
)
from funsuite_bgc_np.classyfire import (
    DEFAULT_MIRROR as CF_MIRROR,
)
from funsuite_bgc_np.classyfire import (
    MATCH_EXACT,
    MATCH_STEREO_FREE,
    ClassyFireClient,
    ClassyFireConfig,
    ClassyFireError,
    ClassyFireResponseError,
    ClassyFireTransportError,
    entity_match,
    inchikey_from_smiles,
    parse_entity_response,
    stereo_free_inchikey_from_smiles,
)
from funsuite_bgc_np.consolidation.models import CLASSYFIRE_MATCHED_ON, CLASSYFIRE_STEREO_FREE_TEXT, ChemicalClassificationReport

FIXTURES = Path(__file__).parent / "fixtures" / "classyfire"

#: cyclo(Ala-Trp) and cyclo(Pro-Tyr): BGC_015 and BGC_018 of the Af293 run (SMILES as Chemical Structure wrote them).
ALA_TRP = "O=C(N[C@H]2Cc(c[nH]3)c1c3cccc1)[C@@H](NC2=O)C"
ALA_TRP_KEY = "VDMMFAOUINDEGC-UFBFGSQYSA-N"
ALA_TRP_FLAT = "VDMMFAOUINDEGC-UHFFFAOYSA-N"
PRO_TYR = "O=C(N[C@H]3Cc2ccc(O)cc2)[C@@H]1CCCN1C3=O"
PRO_TYR_KEY = "LSGOTAXPWMCUCK-RYUDHWBXSA-N"
PRO_TYR_FLAT = "LSGOTAXPWMCUCK-UHFFFAOYSA-N"
KEYS = {ALA_TRP: ALA_TRP_KEY, PRO_TYR: PRO_TYR_KEY}
FLAT_KEYS = {ALA_TRP: ALA_TRP_FLAT, PRO_TYR: PRO_TYR_FLAT}


def body(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


MIRROR_ALA_TRP = body("mirror_VDMMFAOUINDEGC-UFBFGSQYSA-N.json")
MIRROR_PRO_TYR = body("mirror_LSGOTAXPWMCUCK-RYUDHWBXSA-N.json")
ORIGIN_ALA_TRP = body("origin_VDMMFAOUINDEGC-UFBFGSQYSA-N.json")

MIRROR_ALA_TRP_URL = cf_url(CF_MIRROR, ALA_TRP_KEY)
ORIGIN_ALA_TRP_URL = cf_url(CF_ORIGIN, ALA_TRP_KEY)
MIRROR_PRO_TYR_URL = cf_url(CF_MIRROR, PRO_TYR_KEY)
ORIGIN_PRO_TYR_URL = cf_url(CF_ORIGIN, PRO_TYR_KEY)


def key_of(smiles: str) -> str:
    return KEYS[smiles]


def flat_of(smiles: str) -> str:
    return FLAT_KEYS[smiles]


def client(tmp_path: Path, transport: FakeCfTransport, *, rdkit: bool = False, **overrides) -> ClassyFireClient:
    cfg = {"cache_dir": tmp_path / "cfcache", "requests_per_second": 0.0, **overrides}
    kwargs: dict = {"transport": transport, "sleep": lambda _s: None}
    if not rdkit:
        kwargs["inchikey_fn"] = key_of
    return ClassyFireClient(ClassyFireConfig(**cfg), **kwargs)


class TestTheRealAnswers:
    """What the services answered on 2026-10-28 (the card's claim, verified live)."""

    def test_the_mirror_answers_the_flat_entity_for_a_stereo_key_and_the_origin_the_exact_one(self) -> None:
        mirror, origin = json.loads(MIRROR_ALA_TRP), json.loads(ORIGIN_ALA_TRP)
        assert mirror["inchikey"] == f"InChIKey={ALA_TRP_FLAT}" and mirror["_id"] == ALA_TRP_FLAT
        assert origin["inchikey"] == f"InChIKey={ALA_TRP_KEY}"
        assert json.loads(MIRROR_PRO_TYR)["inchikey"] == f"InChIKey={PRO_TYR_FLAT}"
        # the same ChemOnt levels, so the flat class is the stereo compound's
        assert [mirror[k]["chemont_id"] for k in ("kingdom", "superclass", "class", "subclass", "direct_parent")] == [
            origin[k]["chemont_id"] for k in ("kingdom", "superclass", "class", "subclass", "direct_parent")
        ]

    def test_rdkit_gives_the_keys_the_services_use(self) -> None:
        assert inchikey_from_smiles(ALA_TRP) == ALA_TRP_KEY and stereo_free_inchikey_from_smiles(ALA_TRP) == ALA_TRP_FLAT
        assert inchikey_from_smiles(PRO_TYR) == PRO_TYR_KEY and stereo_free_inchikey_from_smiles(PRO_TYR) == PRO_TYR_FLAT
        # a structure with no stereo has one key; a charged one keeps its charge layers in the flat key
        assert stereo_free_inchikey_from_smiles("CCO") == inchikey_from_smiles("CCO")
        assert stereo_free_inchikey_from_smiles("OC(=O)C[C@H](N)C(=O)[O-]").endswith("-UHFFFAOYSA-M")


class TestEntityMatch:
    def test_exact_and_stereo_free(self) -> None:
        assert entity_match(ALA_TRP_KEY, ALA_TRP_KEY) == MATCH_EXACT
        assert entity_match(ALA_TRP_FLAT, ALA_TRP_FLAT) == MATCH_EXACT
        assert entity_match(ALA_TRP_KEY, ALA_TRP_FLAT) == MATCH_STEREO_FREE
        assert (MATCH_EXACT, MATCH_STEREO_FREE) == CLASSYFIRE_MATCHED_ON == ("exact_inchikey", "stereo_free_inchikey")

    @pytest.mark.parametrize(
        ("query", "answered"),
        [
            ("VDMMFAOUINDEGC-UFBFGSQYSA-N", "LSGOTAXPWMCUCK-UHFFFAOYSA-N"),  # another skeleton, even with the flat second block
            ("VDMMFAOUINDEGC-UFBFGSQYSA-N", "VDMMFAOUINDEGC-RYUDHWBXSA-N"),  # the same skeleton, another stereo layer
            ("VDMMFAOUINDEGC-UFBFGSQYSA-N", "VDMMFAOUINDEGC-UHFFFAOYSA-M"),  # another protonation
            ("VDMMFAOUINDEGC-UHFFFAOYSA-N", "VDMMFAOUINDEGC-UFBFGSQYSA-N"),  # a stereo entity is never the answer to a flat key
            ("VDMMFAOUINDEGC-UHFFFAOYSA-M", "VDMMFAOUINDEGC-UHFFFAOYSA-N"),  # a flat key of another protonation
        ],
    )
    def test_every_other_difference_is_refused(self, query: str, answered: str) -> None:
        assert entity_match(query, answered) is None

    def test_the_structures_own_flat_key_must_be_the_one_answered(self) -> None:
        assert entity_match(ALA_TRP_KEY, ALA_TRP_FLAT, ALA_TRP_FLAT) == MATCH_STEREO_FREE
        # a charged or isotope-labelled structure has a flat key with another second block: a neutral flat entity is another compound
        assert entity_match(ALA_TRP_KEY, ALA_TRP_FLAT, "VDMMFAOUINDEGC-ABCDEFGHIJ-N") is None

    def test_a_malformed_key_matches_nothing(self) -> None:
        assert entity_match(ALA_TRP_KEY, "VDMMFAOUINDEGC") is None


class TestParseEntityResponse:
    def test_the_stereo_free_entity_of_the_same_skeleton_is_returned(self) -> None:
        entity = parse_entity_response(ALA_TRP, ALA_TRP_KEY, 200, CF_JSON, MIRROR_ALA_TRP)
        assert entity is not None and entity["inchikey"] == ALA_TRP_FLAT
        assert entity["kingdom"]["name"] == "Organic compounds" and entity["subclass"]["name"] == "Amino acids, peptides, and analogues"

    def test_another_entity_is_still_refused_without_a_retry(self) -> None:
        with pytest.raises(ClassyFireResponseError, match="answered entity VDMMFAOUINDEGC-UHFFFAOYSA-N to a request for LSGOTAXPWMCUCK-RYUDHWBXSA-N") as info:
            parse_entity_response(PRO_TYR, PRO_TYR_KEY, 200, CF_JSON, MIRROR_ALA_TRP)
        assert info.value.retryable is False

    def test_the_structures_own_flat_key_is_asked_only_of_a_stereo_free_answer(self) -> None:
        asked: list[str] = []

        def flat() -> str:
            asked.append("flat")
            return ALA_TRP_FLAT

        assert parse_entity_response(ALA_TRP, ALA_TRP_KEY, 200, CF_JSON, ORIGIN_ALA_TRP, flat_inchikey=flat) is not None
        assert asked == []
        assert parse_entity_response(ALA_TRP, ALA_TRP_KEY, 200, CF_JSON, MIRROR_ALA_TRP, flat_inchikey=flat) is not None
        assert asked == ["flat"]
        with pytest.raises(ClassyFireResponseError):
            parse_entity_response(ALA_TRP, ALA_TRP_KEY, 200, CF_JSON, MIRROR_ALA_TRP, flat_inchikey=lambda: "VDMMFAOUINDEGC-ABCDEFGHIJ-N")


class TestTheClientAcceptsTheStereoFreeEntityFlagged:
    def test_the_mirror_answer_alone_is_accepted_with_both_keys_and_its_response_hash(self, tmp_path: Path) -> None:
        transport = FakeCfTransport({("GET", MIRROR_ALA_TRP_URL): [(200, MIRROR_ALA_TRP)], ("GET", ORIGIN_ALA_TRP_URL): [(404, ORIGIN_MISS)]})
        result = client(tmp_path, transport).classify(ALA_TRP)
        assert (result.matched_on, result.stereo_free) == (MATCH_STEREO_FREE, True)
        assert (result.inchikey, result.entity_inchikey) == (ALA_TRP_KEY, ALA_TRP_FLAT)
        assert (result.source, result.via, result.from_cache) == (CF_MIRROR, "entity", False)
        assert result.label("class") == "Carboxylic acids and derivatives" and result.method == "upstream:classyfire@2.1"
        # T452's REST record is the one of the answer that held the entity (the mirror's), hash of the body as received
        assert result.response["response_sha256"] == hashlib.sha256(MIRROR_ALA_TRP).hexdigest()
        assert result.response["response_bytes"] == len(MIRROR_ALA_TRP) and result.response["source"] == CF_MIRROR
        assert result.response["reproducible"] is False and result.response["service_version"] == "2.1"
        # the origin was asked for the exact entity and missed; nothing was submitted
        assert transport.urls() == [MIRROR_ALA_TRP_URL, ORIGIN_ALA_TRP_URL] and transport.posts() == []
        record = result.to_dict()
        assert (record["inchikey"], record["entity_inchikey"], record["matched_on"]) == (ALA_TRP_KEY, ALA_TRP_FLAT, "stereo_free_inchikey")
        assert record["entity_smiles"] == "CC1NC(=O)C(CC2=CNC3=CC=CC=C23)NC1=O"

    def test_an_exact_entity_of_the_next_host_is_better_and_is_taken(self, tmp_path: Path) -> None:
        transport = FakeCfTransport({("GET", MIRROR_ALA_TRP_URL): [(200, MIRROR_ALA_TRP)], ("GET", ORIGIN_ALA_TRP_URL): [(200, ORIGIN_ALA_TRP)]})
        result = client(tmp_path, transport).classify(ALA_TRP)
        assert (result.matched_on, result.stereo_free) == (MATCH_EXACT, False)
        assert (result.inchikey, result.entity_inchikey) == (ALA_TRP_KEY, ALA_TRP_KEY)
        assert (result.source, result.via) == (CF_ORIGIN, "entity")
        assert result.response["response_sha256"] == hashlib.sha256(ORIGIN_ALA_TRP).hexdigest() and result.response["source"] == CF_ORIGIN
        assert result.entity_smiles == "C[C@@H]1NC(=O)[C@H](CC2=CNC3=CC=CC=C23)NC1=O"

    def test_an_unreachable_origin_keeps_the_stereo_free_answer(self, tmp_path: Path) -> None:
        boom = ClassyFireTransportError("", "ConnectionRefusedError: [Errno 61]")
        transport = FakeCfTransport({("GET", MIRROR_ALA_TRP_URL): [(200, MIRROR_ALA_TRP)], ("GET", ORIGIN_ALA_TRP_URL): [boom]})
        result = client(tmp_path, transport, max_retries=1).classify(ALA_TRP)
        assert result.matched_on == MATCH_STEREO_FREE and result.source == CF_MIRROR
        assert result.response["response_sha256"] == hashlib.sha256(MIRROR_ALA_TRP).hexdigest()

    def test_a_mirror_only_lookup_accepts_it_and_never_submits_a_query(self, tmp_path: Path) -> None:
        transport = FakeCfTransport({("GET", MIRROR_PRO_TYR_URL): [(200, MIRROR_PRO_TYR)]})
        result = client(tmp_path, transport, endpoint="", submit_queries=False).classify(PRO_TYR)
        assert (result.matched_on, result.inchikey, result.entity_inchikey) == (MATCH_STEREO_FREE, PRO_TYR_KEY, PRO_TYR_FLAT)
        assert transport.urls() == [MIRROR_PRO_TYR_URL]

    def test_the_second_host_answering_a_stereo_free_entity_is_accepted_the_same_way(self, tmp_path: Path) -> None:
        transport = FakeCfTransport({("GET", MIRROR_PRO_TYR_URL): [(200, mirror_miss(PRO_TYR_KEY))], ("GET", ORIGIN_PRO_TYR_URL): [(200, MIRROR_PRO_TYR)]})
        result = client(tmp_path, transport).classify(PRO_TYR)
        assert (result.matched_on, result.source) == (MATCH_STEREO_FREE, CF_ORIGIN)
        assert result.response["source"] == CF_ORIGIN and result.response["response_sha256"] == hashlib.sha256(MIRROR_PRO_TYR).hexdigest()

    def test_any_other_entity_stays_refused_and_is_not_cached(self, tmp_path: Path) -> None:
        # the mirror answers the entity of ANOTHER structure (Ala-Trp's) to a request for Pro-Tyr's key
        transport = FakeCfTransport({("GET", MIRROR_PRO_TYR_URL): [(200, MIRROR_ALA_TRP)]})
        c = client(tmp_path, transport)
        with pytest.raises(ClassyFireError, match="answered entity VDMMFAOUINDEGC-UHFFFAOYSA-N to a request for LSGOTAXPWMCUCK-RYUDHWBXSA-N"):
            c.classify(PRO_TYR)
        assert transport.urls() == [MIRROR_PRO_TYR_URL] and not list((tmp_path / "cfcache").rglob("*.json"))

    def test_the_structures_own_stereo_free_key_is_checked_when_the_keys_come_from_rdkit(self, tmp_path: Path) -> None:
        transport = FakeCfTransport({("GET", MIRROR_ALA_TRP_URL): [(200, MIRROR_ALA_TRP)], ("GET", ORIGIN_ALA_TRP_URL): [(404, ORIGIN_MISS)]})
        result = client(tmp_path, transport, rdkit=True).classify(ALA_TRP)
        assert (result.matched_on, result.inchikey, result.entity_inchikey) == (MATCH_STEREO_FREE, ALA_TRP_KEY, ALA_TRP_FLAT)
        # a flat key that is not this structure's own (a charge or isotope layer the entity lacks) is refused
        other = ClassyFireClient(
            ClassyFireConfig(cache_dir=tmp_path / "other", requests_per_second=0.0),
            transport=FakeCfTransport({("GET", MIRROR_ALA_TRP_URL): [(200, MIRROR_ALA_TRP)]}),
            sleep=lambda _s: None,
            inchikey_fn=key_of,
            flat_inchikey_fn=lambda _smiles: "VDMMFAOUINDEGC-ABCDEFGHIJ-N",
        )
        with pytest.raises(ClassyFireError, match="answered entity"):
            other.classify(ALA_TRP)


class TestTheCacheEntry:
    def _written(self, tmp_path: Path, smiles: str = ALA_TRP) -> tuple[ClassyFireClient, dict]:
        transport = FakeCfTransport({("GET", MIRROR_ALA_TRP_URL): [(200, MIRROR_ALA_TRP)], ("GET", ORIGIN_ALA_TRP_URL): [(404, ORIGIN_MISS)]})
        c = client(tmp_path, transport)
        c.classify(smiles)
        path = c._cache_path(ALA_TRP_KEY)
        return c, json.loads(path.read_text(encoding="utf-8"))

    def test_the_entry_keeps_the_flag_and_both_keys_and_a_cache_hit_returns_them(self, tmp_path: Path) -> None:
        c, entry = self._written(tmp_path)
        assert (entry["inchikey"], entry["entity_inchikey"], entry["matched_on"]) == (ALA_TRP_KEY, ALA_TRP_FLAT, "stereo_free_inchikey")
        assert entry["entity"]["inchikey"] == ALA_TRP_FLAT
        again = client(tmp_path, FakeCfTransport({})).classify(ALA_TRP)  # no request: the cache answers
        assert again.from_cache and again.matched_on == MATCH_STEREO_FREE
        assert (again.inchikey, again.entity_inchikey) == (ALA_TRP_KEY, ALA_TRP_FLAT)
        assert again.response["response_sha256"] == hashlib.sha256(MIRROR_ALA_TRP).hexdigest()
        assert c.cache_hits == 0

    def test_an_entry_written_before_t462_reads_not_recorded_never_inferred(self, tmp_path: Path) -> None:
        # the entity of the key asked for, no matched_on: an older entry
        transport = FakeCfTransport({("GET", ORIGIN_ALA_TRP_URL): [(200, ORIGIN_ALA_TRP)], ("GET", MIRROR_ALA_TRP_URL): [(404, ORIGIN_MISS)]})
        c = client(tmp_path, transport, mirror="")
        c.classify(ALA_TRP)
        path = c._cache_path(ALA_TRP_KEY)
        entry = json.loads(path.read_text(encoding="utf-8"))
        for key in ("matched_on", "entity_inchikey"):
            entry.pop(key)
        path.write_text(json.dumps(entry), encoding="utf-8")
        old = client(tmp_path, FakeCfTransport({})).classify(ALA_TRP)
        assert old.from_cache and old.matched_on is None and old.to_dict()["matched_on"] is None
        assert (old.inchikey, old.entity_inchikey) == (ALA_TRP_KEY, ALA_TRP_KEY)

    def test_an_older_entry_holding_the_flat_entity_under_a_stereo_key_is_not_taken_as_stereo_free(self, tmp_path: Path) -> None:
        c, entry = self._written(tmp_path)
        path = c._cache_path(ALA_TRP_KEY)
        entry.pop("matched_on")
        entry.pop("entity_inchikey")
        path.write_text(json.dumps(entry), encoding="utf-8")
        transport = FakeCfTransport({("GET", MIRROR_ALA_TRP_URL): [(200, MIRROR_ALA_TRP)], ("GET", ORIGIN_ALA_TRP_URL): [(404, ORIGIN_MISS)]})
        fresh = client(tmp_path, transport).classify(ALA_TRP)  # asked again, and then flagged by the answer itself
        assert not fresh.from_cache and fresh.matched_on == MATCH_STEREO_FREE and transport.calls

    @pytest.mark.parametrize("mutation", [{"matched_on": "exact_inchikey"}, {"matched_on": "nearly"}, {"entity_inchikey": "VDMMFAOUINDEGC-ABCDEFGHIJ-N"}])
    def test_an_entry_that_contradicts_its_own_keys_is_ignored(self, tmp_path: Path, mutation: dict) -> None:
        c, entry = self._written(tmp_path)
        c._cache_path(ALA_TRP_KEY).write_text(json.dumps({**entry, **mutation}), encoding="utf-8")
        transport = FakeCfTransport({("GET", MIRROR_ALA_TRP_URL): [(200, MIRROR_ALA_TRP)], ("GET", ORIGIN_ALA_TRP_URL): [(404, ORIGIN_MISS)]})
        result = client(tmp_path, transport).classify(ALA_TRP)
        assert not result.from_cache and result.matched_on == MATCH_STEREO_FREE


class TestChemicalClassificationOverTheRealAnswers:
    """The step, end to end, over the real mirror answers for the two stereo structures of the Af293 run."""

    @staticmethod
    def _sample(tmp_path: Path) -> Path:
        sample = tmp_path / "sample_af293"
        (sample / "chemical_structure").mkdir(parents=True)
        (sample / "chemical_structure" / "chemical_structure.json").write_text(
            json.dumps(
                {
                    "sample_id": sample.name,
                    "predictions": [
                        {"bgc_id": "BGC_015_NC_007196.1", "consensus_class": "NRPS", "predicted_structure_smiles": ALA_TRP},
                        {"bgc_id": "BGC_018_NC_007196.1", "consensus_class": "NRPS", "predicted_structure_smiles": PRO_TYR},
                    ],
                }
            )
        )
        return sample

    def _run(self, tmp_path: Path, transport: FakeCfTransport) -> tuple[Path, ChemicalClassificationReport]:
        sample = self._sample(tmp_path)
        report = ChemicalClassifier().process_sample(
            sample,
            skip_bgc_mac=True,
            skip_npclassifier=True,
            classyfire_client=ClassyFireClient(
                ClassyFireConfig(cache_dir=tmp_path / "cfcache", requests_per_second=0.0), transport=transport, sleep=lambda _s: None
            ),
        )
        return sample, report

    def test_two_of_two_are_classified_flagged_and_the_step_says_so(self, tmp_path: Path) -> None:
        transport = FakeCfTransport(
            {
                ("GET", MIRROR_ALA_TRP_URL): [(200, MIRROR_ALA_TRP)],
                ("GET", ORIGIN_ALA_TRP_URL): [(404, ORIGIN_MISS)],
                ("GET", MIRROR_PRO_TYR_URL): [(200, MIRROR_PRO_TYR)],
                ("GET", ORIGIN_PRO_TYR_URL): [(404, ORIGIN_MISS)],
            }
        )
        sample, report = self._run(tmp_path, transport)
        assert report.metadata["classyfire_classified"] == 2 and report.metadata["classyfire_stereo_free"] == 2
        assert transport.posts() == []
        by_bgc = {c.bgc_id: c for c in report.classifications}
        ala = by_bgc["BGC_015_NC_007196.1"]
        assert (ala.classyfire_kingdom, ala.classyfire_class) == ("Organic compounds", "Carboxylic acids and derivatives")
        block = ala.metadata["classyfire"]
        assert (block["inchikey"], block["entity_inchikey"], block["matched_on"]) == (ALA_TRP_KEY, ALA_TRP_FLAT, "stereo_free_inchikey")
        assert ala.metadata["provenance"]["classyfire"] == "upstream:classyfire@2.1"  # method unchanged
        assert "classyfire_error" not in ala.metadata
        # T452: it counts as answered (not degraded), with its REST record, and the status says what the answers are
        status = report.step_status
        assert status is not None and status.level == "complete"
        cf = next(t for t in status.tools if t.tool == "classyfire")
        assert (cf.state, cf.eligible, cf.answered, cf.missing) == ("answered", 2, 2, 0)
        assert cf.rest is not None and cf.rest.answers == 2 and cf.rest.answers_with_hash == 2
        assert cf.caveat == f"{CLASSYFIRE_STEREO_FREE_TEXT}: 2 of 2 BGCs with a ClassyFire answer."
        assert status.summary.endswith(cf.caveat) or cf.caveat in status.summary
        # the report on disk and the TSV carry the flag
        on_disk = json.loads((sample / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert on_disk["classifications"][0]["metadata"]["classyfire"]["matched_on"] == "stereo_free_inchikey"
        assert on_disk["metadata"]["classyfire_stereo_free"] == 2
        with open(sample / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            rows = {r["bgc_id"]: r for r in reader}
            assert reader.fieldnames[-7] == "classyfire_matched_on"  # T603 appends three columns after it, T454 two more, T470 one more
        assert {r["classyfire_matched_on"] for r in rows.values()} == {"stereo_free_inchikey"}
        assert rows["BGC_015_NC_007196.1"]["classyfire_class"] == "Carboxylic acids and derivatives"

    def test_an_exact_answer_has_no_caveat_and_a_record_with_no_answer_has_na_in_the_tsv(self, tmp_path: Path) -> None:
        transport = FakeCfTransport(
            {
                ("GET", MIRROR_ALA_TRP_URL): [(200, MIRROR_ALA_TRP)],
                ("GET", ORIGIN_ALA_TRP_URL): [(200, ORIGIN_ALA_TRP)],
                ("GET", MIRROR_PRO_TYR_URL): [(200, mirror_miss(PRO_TYR_KEY))],
                ("GET", ORIGIN_PRO_TYR_URL): [(404, ORIGIN_MISS)],
                ("POST", QUERIES_URL): [(500, {"status": 500, "error": "Internal Server Error"})],
            }
        )
        sample, report = self._run(tmp_path, transport)
        assert report.metadata["classyfire_stereo_free"] == 0 and report.metadata["classyfire_classified"] == 1
        cf = next(t for t in report.step_status.tools if t.tool == "classyfire")
        assert cf.state == "degraded" and (cf.answered, cf.missing) == (1, 1) and cf.caveat is None
        assert report.classifications[0].metadata["classyfire"]["matched_on"] == "exact_inchikey"
        with open(sample / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as f:
            rows = {r["bgc_id"]: r for r in csv.DictReader(f, delimiter="\t")}
        assert rows["BGC_015_NC_007196.1"]["classyfire_matched_on"] == "exact_inchikey"
        assert rows["BGC_018_NC_007196.1"]["classyfire_matched_on"] == "N/A"

    def test_a_record_of_an_older_report_without_the_key_says_no_caveat(self) -> None:
        from funsuite_bgc_np.step_status import classification_status

        older = ChemicalClassificationReport.model_validate(
            {
                "sample_id": "old",
                "created_at": "2026-10-01T00:00:00+00:00",
                "total_classified_bgcs": 1,
                "classifications": [
                    {
                        "bgc_id": "BGC_1",
                        "predicted_structure_smiles": ALA_TRP,
                        "classyfire_kingdom": "Organic compounds",
                        "metadata": {"classyfire": {"inchikey": ALA_TRP_KEY}},
                    }
                ],
                "classification_tsv_path": "x.tsv",
                "metadata": {},
            }
        )
        cf = next(t for t in classification_status(older).tools if t.tool == "classyfire")
        assert cf.state == "answered" and cf.caveat is None
