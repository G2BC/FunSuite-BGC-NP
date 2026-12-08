"""The transcription-factor signatures the PI's list lacks, proposed by ``mine_tf_candidates.py`` (T779, the user, 2026-11-11).

The script (``src/funsuite_bgc_np/resources/tf/mine_tf_candidates.py``, a maintainer script nothing imports) reads InterPro 110.0's
catalogue, InterPro2GO and the pinned Gene Ontology and proposes, in ``tf_candidates_proposed.tsv``, the InterPro entries and member
signatures that are transcription-factor DNA-binding domains and that ``tf_domains.tsv`` does not match. The table is a proposal the
user decides on: nothing reads it at run time. These tests run the script on cut-down excerpts of the real files
(``tests/fixtures/annotation/transcription_factors/mining/``, README there: a few entries, the GO terms they name, and six genes of
the Starbase batch) and check the committed table.
"""

from __future__ import annotations

import csv
import functools
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np.bgc_annotate import tf
from funsuite_bgc_np.go_ontology import GoOntology

REPO_ROOT = Path(__file__).resolve().parents[1]
RESOURCES = REPO_ROOT / "src" / "funsuite_bgc_np" / "resources" / "tf"
MINING = REPO_ROOT / "tests" / "fixtures" / "annotation" / "transcription_factors" / "mining"
TABLE = RESOURCES / "tf_candidates_proposed.tsv"


@functools.cache
def _miner():
    """``mine_tf_candidates.py`` loaded by path (a maintainer script nothing imports); listed in ``sys.modules`` while it runs its body."""
    name = "mine_tf_candidates_under_test"
    spec = importlib.util.spec_from_file_location(name, RESOURCES / "mine_tf_candidates.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@functools.cache
def _excerpt():
    entries = json.loads((MINING / "entries.json").read_text(encoding="utf-8"))
    ipr_go = json.loads((MINING / "goterms.ipr.json").read_text(encoding="utf-8"))
    return entries, ipr_go, GoOntology.from_files(MINING)


#: The proposals the user took on 2026-11-11 (groups A and B, and the AflR region IPR013700): they are in the list now. The tests that show the proposals as they stood
#: (the tiers, the roles, the batch counts) run on the list without them; the ones about what is left out run on the list itself.
ACCEPTED_FROM_THE_PROPOSALS = frozenset(
    "IPR051059 PTHR40626 IPR040167 PTHR11037 IPR039355 PTHR10071 IPR050987 PTHR46910 PTHR37012 PTHR40618 PTHR37540 PTHR23235 IPR036864 IPR046347 IPR013700".split()
)
#: Group D (2026-12-08): the nine proposals that had been deferred (they moved no gene of the 368-Starship batch), accepted with the treatments of groups A
#: and B. Six join the list as rows; the PRINTS member of IPR002112 and the two members of IPR036395 are carried by their entries.
GROUP_D_ACCEPTED = frozenset("IPR050815 PTHR47338 IPR000837 PTHR23351 IPR036395 G3DSA:3.90.430.10 SSF57879 IPR002112 PR00043".split())


def _list_before_the_decision():
    return [entry for entry in tf.load_tf_list() if entry.accession not in ACCEPTED_FROM_THE_PROPOSALS]


def _mined(ipr_go=None, tf_list=None):
    entries, mapping, ontology = _excerpt()
    tf_list = _list_before_the_decision() if tf_list is None else tf_list
    return _miner().mine_catalogue(entries, ipr_go if ipr_go is not None else mapping, ontology, tf_list, tf.load_te_domains())


class TestTheTiers:
    def test_tier_1_is_transcription_factor_activity_or_a_descendant(self):
        _, ipr_go, ontology = _excerpt()
        tier = _miner().tier_of
        assert tier(ontology, ipr_go["IPR039355"]) == (1, ("GO:0003700",))  # GATA: GO:0003700 itself
        # IPR001138 (the Zn(2)Cys(6) domain) is mapped to GO:0000981, "DNA-binding transcription factor activity, RNA polymerase
        # II-specific", a descendant of GO:0003700
        assert ontology.ancestors("GO:0000981") >= {"GO:0003700"}
        assert tier(ontology, ipr_go["IPR001138"]) == (1, ("GO:0000981",))

    def test_tier_2_is_dna_binding_and_transcription_regulation_without_transcription_factor_activity(self):
        _, ipr_go, ontology = _excerpt()
        assert ipr_go["IPR013700"] == ["GO:0003677", "GO:0005634", "GO:0045122", "GO:0006355"]
        assert _miner().tier_of(ontology, ipr_go["IPR013700"]) == (2, ("GO:0003677", "GO:0006355"))
        # one of the two is not enough, and an entry with neither is tier 0
        assert _miner().tier_of(ontology, ["GO:0003677"]) == (0, ())
        assert _miner().tier_of(ontology, ["GO:0006355"]) == (0, ())
        assert _miner().tier_of(ontology, ipr_go["IPR000719"]) == (0, ())  # a protein kinase

    def test_a_descendant_of_dna_binding_counts_as_dna_binding(self):
        _, _, ontology = _excerpt()
        assert ontology.ancestors("GO:0043565") >= {"GO:0003677"}  # sequence-specific DNA binding
        assert _miner().tier_of(ontology, ["GO:0043565", "GO:0006355"])[0] == 2

    def test_an_obsolete_or_unknown_go_id_gives_no_tier(self):
        _, _, ontology = _excerpt()
        assert _miner().go_terms_below(ontology, ["GO:9999999", "not a go id"]) == {}


class TestTheCatalogue:
    def test_the_candidates_are_the_unlisted_entries_with_their_members(self):
        found = _mined()
        entries = {a for a, c in found.items() if c.kind == "interpro_entry"}
        assert entries == {"IPR000524", "IPR013700", "IPR036864", "IPR039355", "IPR046347", "IPR051059"}
        members = {a: c.integrated_in for a, c in found.items() if c.kind == "member_signature"}
        assert members["PTHR40626"] == "IPR051059" and members["PTHR10071"] == "IPR039355" and members["PF08493"] == "IPR013700"
        assert members["SSF57959"] == "IPR046347" and members["cd07377"] == "IPR000524"
        # a PANTHER subfamily is never a row: InterProScan writes a PANTHER match's accession as the family
        assert not any(":SF" in a for a in found)

    def test_what_the_list_already_matches_is_left_out(self):
        found = _mined(tf_list=tf.load_tf_list())
        listed = _miner().already_matched(tf.load_tf_list())
        assert {"IPR001138", "PF00172", "cd12148", "cd14688", "PTHR47785", "IPR004827", *ACCEPTED_FROM_THE_PROPOSALS} <= listed
        assert not set(found) & listed
        # IPR001138 is listed and so are the signatures integrated in it (a match of SM00066 or PS50048 carries the entry)
        assert not {"IPR001138", "SM00066", "PS50048", "PS00463", "cd00067", "PF00172"} & set(found)
        # the proposals the user took are in the list, so a new run proposes none of them nor the members integrated in the superfamilies
        assert not ACCEPTED_FROM_THE_PROPOSALS & set(found) and not {"SSF57701", "G3DSA:4.10.240.10", "SSF57959", "PF08493"} & set(found)
        assert set(found) == {"IPR000524", "PR00035", "SM00345", "PF00392", "PS50949", "cd07377"}  # PF08493 is integrated in IPR013700, which the list holds

    def test_an_entry_with_no_transcription_factor_mapping_is_no_candidate(self):
        assert not {"IPR000719", "SM00220", "PF00069"} & set(_mined())

    @pytest.mark.parametrize(
        ("accession", "tier", "role", "flags"),
        [
            ("IPR051059", 1, "dbd", ()),
            ("PTHR40626", 1, "dbd", ()),
            ("IPR039355", 1, "dbd", ()),
            ("IPR013700", 2, "conditional", ()),  # DNA binding and regulation, no transcription factor activity
            ("PF08493", 2, "conditional", ()),
            ("IPR046347", 1, "conditional", ("superfamily_suspected",)),  # a homologous superfamily is conditional by default
            ("SSF57959", 1, "conditional", ("superfamily_suspected",)),
            ("IPR000524", 1, "conditional", ("bacterial_type",)),  # GntR: a bacterial-type regulator
            ("PR00035", 1, "conditional", ("bacterial_type",)),  # a member takes the flags its entry's name gives
            ("SM00345", 1, "conditional", ("bacterial_type",)),
        ],
    )
    def test_the_proposed_role_and_flags(self, accession, tier, role, flags):
        candidate = _mined()[accession]
        assert (candidate.tier, candidate.role, candidate.flags) == (tier, role, flags)
        assert candidate.rationale.startswith(f"tier {tier}")

    def test_a_transposable_element_dna_binding_domain_is_not_a_transcription_factor(self):
        """IPR006600 (HTH CenpB-type DNA-binding domain, member PF03221 of ``te_domains.tsv``) has no InterPro2GO term; the test maps it as
        a DNA-binding, transcription-regulating domain (synthetic) to exercise the rule: it is ``not_tf`` with the flag ``te_confusable``."""
        entries, ipr_go, _ = _excerpt()
        assert "IPR006600" not in ipr_go and "PF03221" in tf.load_te_domains()
        found = _mined({**ipr_go, "IPR006600": ["GO:0043565", "GO:0006355"]})
        assert (found["IPR006600"].role, found["IPR006600"].te_check) == ("not_tf", "te_domains")
        assert "te_confusable" in found["IPR006600"].flags and found["PF03221"].role == "not_tf"
        # mapped to transcription factor activity (tier 1) it stays dbd, discounted beside a TE family as the list does Psq
        found = _mined({**ipr_go, "IPR006600": ["GO:0003700"]})
        assert (found["IPR006600"].role, found["IPR006600"].flags) == ("dbd", ("te_confusable",))

    @pytest.mark.parametrize(
        "name",
        ["Transposase, Tc5", "CENP-B N-terminal DNA-binding domain", "Psq domain", "Pipsqueak", "IS1 transposase", "Integrase, catalytic core", "Mariner Mos1 transposase"],
    )
    def test_the_names_of_transposable_element_dna_binding_domains(self, name):
        assert _miner().te_check("IPR000000", name, frozenset()) == "name"

    def test_a_name_that_is_no_transposable_element_passes(self):
        assert _miner().te_check("IPR000000", "Zn(2)-C6 fungal-type DNA-binding domain", frozenset()) == ""


class TestTheBatch:
    def test_the_genes_the_batch_holds(self):
        batch = _miner().read_batch(MINING / "batch")
        assert batch.samples == 6 and len(batch.genes()) == 6
        assert {gene: role for gene, role in batch.roles.items()} == {
            ("SSB000034.1", "SSB000034.1_g00030"): "regulation",
            ("SSB000115.1", "SSB000115.1_g01090"): "unknown_conserved",
            ("SSB000142.1", "SSB000142.1_g00190"): "unknown_conserved",
            ("SSB000145.1", "SSB000145.1_g00830"): "regulation",
            ("SSB000251.1", "SSB000251.1_g00430"): "unknown_conserved",
            ("SSB002298.1", "SSB002298.1_g00550"): "unknown_conserved",
        }

    def _counted(self):
        module = _miner()
        entries, _, _ = _excerpt()
        batch = module.read_batch(MINING / "batch")
        found, tf_list = _mined(), _list_before_the_decision()
        found.update(module.discover_tier3(entries, batch, tf_list, found))
        module.count_batch(found, batch, tf_list, tf.load_te_domains())
        return module, batch, found

    def test_tier_3_is_an_unintegrated_signature_whose_name_states_a_dna_binding_tf_domain(self):
        _, _, found = self._counted()
        tier3 = {a: c for a, c in found.items() if c.tier == 3}
        assert set(tier3) == {"PTHR37012", "cd18186", "G3DSA:3.30.160.60"}
        assert tier3["PTHR37012"].role == "dbd"  # "B-ZIP TRANSCRIPTION FACTOR (EUROFUNG)-RELATED": it says a transcription factor
        assert tier3["cd18186"].role == "conditional"  # a BTB domain: the keyword is in the description, not a TF domain
        assert tier3["G3DSA:3.30.160.60"].flags == ("superfamily_suspected",)

    def test_a_gene_the_list_already_explains_is_not_moved(self):
        """SSB000145.1_g00830 carries IPR051059 and is ``regulation`` already (the list's C2H2 entry IPR013087 and PF04082); the GATA gene is
        ``unknown_conserved`` and nothing in the list matches it; the two bZIP-superfamily genes carry cd14688, which the list holds
        since T779, so they move with it and not with this candidate. (On the list before the user took the families and superfamilies.)"""
        _, _, found = self._counted()
        assert found["IPR051059"].genes == {("SSB000145.1", "SSB000145.1_g00830")} and not found["IPR051059"].movable
        assert found["IPR039355"].movable == {("SSB002298.1", "SSB002298.1_g00550")} and not found["IPR039355"].co_listed
        assert found["IPR046347"].genes == {("SSB000115.1", "SSB000115.1_g01090"), ("SSB000142.1", "SSB000142.1_g00190")}
        assert not found["IPR046347"].movable and found["IPR046347"].co_listed["cd14688"] == 2
        assert found["cd18186"].movable == {("SSB000251.1", "SSB000251.1_g00430")}

    def test_the_table_ranks_by_the_genes_it_would_move(self):
        module, batch, found = self._counted()
        rows = module.table_rows(found, batch, "110.0", "2026-08-05", "fixture")
        assert tuple(rows[0]) == module.CANDIDATE_COLUMNS
        moved = [int(r["genes_to_regulation_estimate"]) for r in rows]
        assert moved == sorted(moved, reverse=True) and moved[0] == 1
        assert {r["accession"] for r in rows} == {a for a, c in found.items() if c.genes}  # only what a batch gene carries
        assert {r["curation_status"] for r in rows} == {"proposed"} and {r["method"] for r in rows} == {module.METHOD}
        by = {r["accession"]: r for r in rows}
        assert by["IPR039355"]["batch_genes"] == "1" and by["IPR039355"]["batch_genes_not_regulation"] == "1"
        assert by["IPR039355"]["roles_not_regulation"] == "unknown_conserved:1" and by["IPR039355"]["go_terms"] == "GO:0003700 DNA-binding transcription factor activity"
        assert by["IPR051059"]["batch_genes_not_regulation"] == "0" and by["IPR051059"]["co_listed_entries"].startswith("IPR013087:1")  # T816: the valid C2H2 entry

    def test_what_would_move_if_every_dbd_candidate_were_accepted(self):
        module, batch, found = self._counted()
        rows = module.table_rows(found, batch, "110.0", "2026-08-05", "fixture")
        result = module.summary(found, batch, rows)["genes_to_regulation_if_every_dbd_candidate_is_accepted"]
        assert result["all_dbd"] == 1 == result["without_te_confusable"] == result["tier1_dbd"] and result["tier3_dbd"] == 0

    def test_the_same_inputs_give_the_same_bytes(self, tmp_path):
        module, batch, found = self._counted()
        first, second = tmp_path / "a.tsv", tmp_path / "b.tsv"
        module.write_table(first, module.table_rows(found, batch, "110.0", "2026-08-05", "fixture"))
        module.write_table(second, module.table_rows(dict(reversed(list(found.items()))), batch, "110.0", "2026-08-05", "fixture"))
        assert first.read_bytes() == second.read_bytes()


class TestTheProposalIsNotTheList:
    """The table is a proposal: the annotator never reads it, and it holds nothing the list already matches."""

    def rows(self):
        with TABLE.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle, delimiter="\t"))

    def test_the_list_loader_reads_the_list_and_the_te_families_and_nothing_else(self, monkeypatch):
        read: list[str] = []
        real = tf._resource
        monkeypatch.setattr(tf, "_resource", lambda name: (read.append(name), real(name))[1])
        tf.load_tf_list.__wrapped__()
        tf.load_te_domains.__wrapped__()
        assert read == [tf.TF_DOMAINS_FILE, tf.TE_DOMAINS_FILE]
        # no module of the package but the script names the table or the decisions
        offenders = [
            p
            for p in (REPO_ROOT / "src").rglob("*.py")
            if ("tf_candidates_proposed" in p.read_text(encoding="utf-8") or "tf_candidate_decisions" in p.read_text(encoding="utf-8"))
            and p.name not in ("mine_tf_candidates.py", "build_tf_resources.py")  # the second names it in the validation document's words
        ]
        assert offenders == []

    def test_every_candidate_is_proposed_and_none_is_already_in_the_list(self):
        rows = self.rows()
        module = _miner()
        with TABLE.open(encoding="utf-8", newline="") as handle:
            assert tuple(csv.DictReader(handle, delimiter="\t").fieldnames or ()) == module.CANDIDATE_COLUMNS
        assert {r["curation_status"] for r in rows} <= {"proposed"} and {r["method"] for r in rows} <= {module.METHOD}
        listed = module.already_matched(tf.load_tf_list())
        assert not {r["accession"] for r in rows} & listed
        entries = {e.accession for e in tf.load_tf_list()}
        assert not {r["accession"] for r in rows} & entries
        assert not {r["integrated_in"] for r in rows if r["integrated_in"]} & {e.accession for e in tf.load_tf_list()}
        assert len({r["accession"] for r in rows}) == len(rows)

    def test_the_table_is_ranked_and_uses_the_lists_vocabulary(self):
        rows = self.rows()
        moved = [int(r["genes_to_regulation_estimate"]) for r in rows]
        assert moved == sorted(moved, reverse=True)
        assert {r["proposed_role"] for r in rows} <= {"dbd", "coregulator", "conditional", "not_tf"}
        flags = {f for r in rows for f in r["proposed_flags"].split(";") if f}
        assert flags <= {"bacterial_type", "te_confusable", "rna_binding", "splicing", "sm_enzyme_confusable", "enzyme_fold", "superfamily_suspected", "name_confusable", "chromatin", "basal_machinery", "signalling", "tf_specific_non_dbd"}
        assert {r["tier"] for r in rows} <= {"1", "2", "3"} and all(r["go_terms"] for r in rows if r["tier"] in ("1", "2"))
        assert all(r["batch_genes"] and int(r["batch_genes"]) >= 1 for r in rows)  # made with a batch: only what a gene carries

    def test_the_f_box_and_every_accepted_signature_are_not_proposals(self):
        accessions = {r["accession"] for r in self.rows()}
        assert not accessions & {"cd09917", "cd14688", "cd14686", "cd12148", "PTHR47785", *ACCEPTED_FROM_THE_PROPOSALS}

    def test_the_table_holds_no_rejected_candidate_and_marks_what_was_deferred(self):
        decisions = _miner().load_decisions()
        rows = self.rows()
        by = {r["accession"]: r for r in rows}
        assert not {a for a, d in decisions.items() if d["decision"] in ("accepted", "rejected")} & set(by)
        assert {a for a, r in by.items() if r["decision"] == "deferred"} == {a for a, d in decisions.items() if d["decision"] == "deferred"}
        # every proposal is decided and none is deferred (group D, the last nine, joined the list on 2026-12-08): the table holds its header alone
        assert rows == [] and TABLE.read_text(encoding="utf-8").count("\n") == 1


class TestTheUsersDecisions:
    """``tf_candidate_decisions.tsv`` (the user, 2026-11-11, "follow all recommendations") records what became of each proposal, so a
    new run does not propose it again."""

    def decisions(self):
        return _miner().load_decisions()

    def test_each_group_has_its_decision_date_words_and_reason(self):
        decisions = self.decisions()
        assert {d["decided_on"] for d in decisions.values() if d["group"] not in ("T817", "D")} == {"2026-11-11"}
        # group D was decided on what each candidate is, with no words of the user for it: the reason says why
        assert {(d["decided_on"], d["user_words"], d["decision"]) for d in decisions.values() if d["group"] == "D"} == {("2026-12-08", "", "accepted")}
        # "follow all recommendations" for the groups, "follow recommendations" for the AflR region (group E), "add them to the list" for the
        # domains the review of card T817 suggested (2026-11-20)
        assert {d["user_words"] for d in decisions.values() if d["group"] not in ("E", "T817", "D")} == {"follow all recommendations (the user, 2026-11-11)"}
        assert {(d["decided_on"], d["user_words"], d["decision"]) for d in decisions.values() if d["group"] == "T817"} == {
            ("2026-11-20", "add them to the list (the user, 2026-11-20)", "accepted")
        }
        assert {d["user_words"] for d in decisions.values() if d["group"] == "E"} == {"follow recommendations (the user, 2026-11-11)"}
        by_group = {}
        for d in decisions.values():
            by_group.setdefault((d["group"], d["decision"]), set()).add(d["reason"])
        assert set(by_group) == {("A", "accepted"), ("B", "accepted"), ("C", "rejected"), ("D", "accepted"), ("E", "accepted"), ("T817", "accepted")}
        assert all(len(reasons) == 1 for key, reasons in by_group.items() if key not in (("B", "accepted"), ("D", "accepted"), ("E", "accepted"), ("T817", "accepted")))
        assert len(by_group[("T817", "accepted")]) == 3  # a DNA-binding domain, a family or regulatory region, a superfamily
        assert len(by_group[("B", "accepted")]) == 3  # the two superfamilies' reason, and one for the members of each of them
        assert len(by_group[("E", "accepted")]) == 2  # the AflR region's reason and its Pfam member's

    def test_accepted_is_groups_a_b_and_e_and_the_list_carries_it(self):
        decisions = self.decisions()
        accepted = {a for a, d in decisions.items() if d["decision"] == "accepted" and d["group"] not in ("T817", "D")}
        assert accepted == ACCEPTED_FROM_THE_PROPOSALS | {"SSF57701", "G3DSA:4.10.240.10", "SSF57959", "PF08493"}
        assert {a for a, d in decisions.items() if d["group"] == "D"} == GROUP_D_ACCEPTED
        # T817's are the list's own rows (the review, not the mined proposals)
        review = {a for a, d in decisions.items() if d["group"] == "T817"}
        assert len(review) == 19 and review <= {e.accession for e in tf.load_tf_list()}
        assert _miner().accepted_but_unlisted(decisions, tf.load_tf_list(), _excerpt()[0]) == []
        # a decision the list does not carry is found
        assert _miner().accepted_but_unlisted({"IPR000524": {"decision": "accepted"}}, tf.load_tf_list(), _excerpt()[0]) == ["IPR000524"]

    def test_rejected_are_the_prosite_sites_and_the_interaction_rna_binding_and_keyword_only_domains(self):
        decisions = self.decisions()
        rejected = {a for a, d in decisions.items() if d["decision"] == "rejected"}
        assert {"IPR030456", "PS00658", "IPR017970", "PS00027", "cd18186", "cd18322", "G3DSA:4.10.60.10", "G3DSA:1.10.10.60", "cd00060", "SSF144232", "PTHR47344", "cd05251", "PTHR10782", "SSF57716"} <= rejected
        assert len(rejected) == 51 and not rejected & ACCEPTED_FROM_THE_PROPOSALS

    def test_no_candidate_is_deferred_and_group_d_joined_the_list(self):
        decisions = self.decisions()
        assert not {a for a, d in decisions.items() if d["decision"] == "deferred"}
        listed = {e.accession for e in tf.load_tf_list()}
        assert {"IPR050815", "PTHR47338", "IPR000837", "PTHR23351", "IPR002112", "IPR036395"} <= listed
        assert not {"G3DSA:3.90.430.10", "SSF57879", "PR00043"} & listed  # carried by their entries, as the members of group B are
        # the entries were accepted on what they are: each says that the batch genes carrying it carry the DNA-binding domain the list holds
        entries = [d for a, d in decisions.items() if a in ("IPR050815", "IPR000837", "IPR036395", "IPR002112")]
        assert all("every batch gene that carries it also carries" in d["reason"] for d in entries)

    def test_a_rejected_candidate_is_not_proposed_again_and_a_deferred_one_is_marked(self):
        module = _miner()
        entries, _, _ = _excerpt()
        found = _mined()
        batch = module.read_batch(MINING / "batch")
        found.update(module.discover_tier3(entries, batch, _list_before_the_decision(), found))
        module.count_batch(found, batch, _list_before_the_decision(), tf.load_te_domains())
        decisions = {
            "cd18186": {"decision": "rejected", "group": "C", "reason": "a protein-interaction domain"},
            "G3DSA:3.30.160.60": {"decision": "deferred", "group": "D", "reason": "waits"},
        }
        rows = {r["accession"]: r for r in module.table_rows(found, batch, "110.0", "2026-08-05", "fixture", 1, decisions)}
        assert "cd18186" not in rows
        assert (rows["G3DSA:3.30.160.60"]["decision"], rows["G3DSA:3.30.160.60"]["decision_reason"]) == ("deferred", "group D: waits")
        assert rows["PTHR37012"]["decision"] == "" == rows["PTHR37012"]["decision_reason"]  # no decision: a new proposal
        assert module.summary(found, batch, list(rows.values()), decisions)["rejected_left_out"] == 1

    def test_a_malformed_decisions_file_stops_the_run(self, tmp_path):
        module = _miner()
        path = tmp_path / "decisions.tsv"
        path.write_text("accession\tdecision\nIPR000001\taccepted\n", encoding="utf-8")
        with pytest.raises(SystemExit, match="does not have the columns"):
            module.load_decisions(path)
        header = "\t".join(module.DECISION_COLUMNS)
        path.write_text(f"{header}\nIPR000001\tn\tmaybe\tC\t2026-11-11\tw\tr\n", encoding="utf-8")
        with pytest.raises(SystemExit, match="maybe"):
            module.load_decisions(path)
        path.write_text(f"{header}\nIPR000001\tn\trejected\tC\t2026-11-11\tw\tr\nIPR000001\tn\trejected\tC\t2026-11-11\tw\tr\n", encoding="utf-8")
        with pytest.raises(SystemExit, match="decided twice"):
            module.load_decisions(path)
        assert module.load_decisions(tmp_path / "missing.tsv") == {}


@pytest.mark.integration
def test_the_committed_tiers_one_and_two_are_what_the_installed_catalogue_gives():
    """With InterProScan 6.0.3.0 and the Gene Ontology installed, the committed table's tier 1 and 2 rows are the script's own
    (same tier, role and flags; the table keeps only the candidates a gene of the batch carries)."""
    from funsuite_bgc_np.go_ontology import go_root
    from funsuite_bgc_np.interproscan import interproscan_dir

    data = interproscan_dir() / "data" / "interpro" / "110.0"
    if not (data / "entries.json").is_file() or not (go_root() / "go-basic.obo").is_file():
        pytest.skip("InterProScan 6.0.3.0 (funsuite setup --tools interproscan) and the Gene Ontology (funsuite setup --tools go) are not installed")
    module = _miner()
    found = module.mine_catalogue(
        json.loads((data / "entries.json").read_text(encoding="utf-8")),
        json.loads((data / "goterms.ipr.json").read_text(encoding="utf-8")),
        GoOntology.from_files(go_root()),
        tf.load_tf_list(),
        tf.load_te_domains(),
    )
    with TABLE.open(encoding="utf-8", newline="") as handle:
        committed = [r for r in csv.DictReader(handle, delimiter="\t") if r["tier"] in ("1", "2")]
    assert committed
    for row in committed:
        candidate = found[row["accession"]]
        assert (str(candidate.tier), candidate.role, ";".join(candidate.flags), candidate.name) == (row["tier"], row["proposed_role"], row["proposed_flags"], row["name"])
