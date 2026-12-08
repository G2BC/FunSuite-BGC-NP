"""T534 part A: antiSMASH's active-site finder as integrity evidence (``docs/bgc_annotate.md`` §11.4, §16.9, P16).

``antismash_harvest`` reads ``modules["antismash.modules.active_site_finder"]`` of the antiSMASH JSON and writes, for each checked PKS-type
domain, an ``integrity_status`` row (``<aSDomain>:<state>``, ``upstream:antismash-asf@<version>``) beside the ``antismash_active_site`` row it has always
written. ``antismash_asf_messages.yaml`` maps every sentence the finder can write; an unknown one stops the harvest. Reconciliation reads the rows
beside T277's: only the domains P16's ``asf.integrity_domains`` lists count toward the gene's integrity and block E1 when degraded.
"""

from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

import pytest
import yaml

from funsuite_bgc_np.annotation_contract import vocabulary
from funsuite_bgc_np.bgc_annotate import antismash_asf as asf
from funsuite_bgc_np.bgc_annotate import reconcile as rc
from funsuite_bgc_np.bgc_annotate.antismash_harvest import HARVEST_VERSION
from funsuite_bgc_np.consolidation.models import AnnotationEvidence

from test_annotation_antismash_harvest import ANNOTATOR, _fixture, _run, _summary, _table, _tree
from test_annotation_reconcile import RESOURCES, done, ev, gene_of, pfam, ref, resources_with, run

TABLE_FILE = Path(asf.__file__).with_name(asf.MESSAGES_FILE)

#: Every sentence the finder wrote in the antiSMASH 8.0.4 JSON of A. fumigatus Af293 (``GCF_000002655.1.json``: 8 records, 117 pairings),
#: with the domain it was written on and how often. Collected on 2026-10-29; the Rickiella edulis and two other JSONs of the author's host add nothing.
AF293_SENTENCES: dict[tuple[str, str], int] = {
    ("ACP", "found active site serine: True"): 2,
    ("ACP", "non-beta-branching ACP"): 2,
    ("PKS_AT", "(Methyl)Malonyl-CoA specificity inconclusive"): 6,
    ("PKS_AT", "Neither malonyl-CoA or methylmalonyl-CoA specific"): 8,
    ("PKS_AT", "found active site serine: True, scaffold matched GHGE: False"): 3,
    ("PKS_AT", "found active site serine: True, scaffold matched GHGE: True"): 11,
    ("PKS_DH", "catalytic triad H,G,P found: False"): 3,
    ("PKS_DH", "catalytic triad H,G,P inconclusive"): 5,
    ("PKS_ER", "ER configuration inconclusive"): 1,
    ("PKS_ER", "ER domain putatively catalyzing 2R-configuration product formation"): 3,
    ("PKS_KR", "KR domain putatively catalyzing D-configuration product formation"): 7,
    ("PKS_KR", "KR domain putatively catalyzing L-configuration product formation"): 2,
    ("PKS_KR", "catalytic triad S,Y,N found: False"): 2,
    ("PKS_KR", "catalytic triad S,Y,N found: True"): 3,
    ("PKS_KR", "catalytic triad S,Y,N inconclusive"): 4,
    ("PKS_KS", "found active site cysteine: True, scaffold matched GSSS: False"): 7,
    ("PKS_KS", "found active site cysteine: True, scaffold matched GSSS: True"): 8,
    ("PKS_KS", "found active site histidines: True"): 15,
    ("Thioesterase", "active site serine present: True"): 1,
    ("p450", "active site cysteine inconclusive"): 64,
}
#: The twelve analyses of ``run_all_analyses`` (antiSMASH 8.0.4, ``analysis.py``).
ANALYSES = {
    "asp_ks", "asp_ks_c", "asp_at", "acp_type", "asp_acp", "asp_pksi_dh", "asp_pksi_kr", "asp_thioesterase", "pksi_er_stereo", "pksi_kr_stereo",
    "pksi_at_spec", "asp_p450_oxy",
}


@pytest.fixture(scope="module")
def table() -> asf.AsfTable:
    return asf.load_table()


# --------------------------------------------------------------------------- the table


class TestTheMessageTable:
    def test_it_lists_the_twelve_analyses_of_the_finder_and_the_domains_they_are_written_on(self, table):
        assert {message.analysis for message in table.messages()} == ANALYSES
        assert set(table.domains) == {"PKS_KS", "PKS_AT", "PKS_DH", "PKS_KR", "PKS_ER", "ACP", "Thioesterase", "p450"}
        assert table.antismash_version == "8.0.4" and table.method_name == "antismash-asf"
        assert yaml.safe_load(TABLE_FILE.read_text(encoding="utf-8"))["curation_status"] == "reviewed"  # read sentence by sentence against the module
        # four meanings: a residue check gives a state; the others give none
        kinds = {message.kind for message in table.messages()}
        assert kinds == set(asf.KINDS)

    def test_every_sentence_of_the_af293_json_is_read_and_counted_by_what_it_means(self, table):
        by_kind: dict[str, int] = {}
        for (domain, sentence), count in AF293_SENTENCES.items():
            read = asf.read_message(table, domain, sentence)
            by_kind[read.entry.kind] = by_kind.get(read.entry.kind, 0) + count
        assert sum(AF293_SENTENCES.values()) == 55 + 9 + 29 + 64  # 117 pairings: 53 PKS-type domains hold more than one sentence
        assert by_kind == {"check": 55, "inconclusive": 9, "prediction": 29, "not_ingested": 64}

    @pytest.mark.parametrize(
        ("domain", "sentences", "state", "lost"),
        [
            ("PKS_KS", ["found active site cysteine: True, scaffold matched GSSS: True", "found active site histidines: True"], "competent", ()),
            ("PKS_KS", ["found active site cysteine: True, scaffold matched GSSS: False", "found active site histidines: True"], "competent", ()),
            ("PKS_KS", ["found active site cysteine: False, scaffold matched GSSS: True", "found active site histidines: True"], "degraded", ("KS active-site cysteine",)),
            ("PKS_KS", ["found active site cysteine: True, scaffold matched GSSS: True", "found active site histidines: False"], "degraded", ("KS C-terminal histidine pair",)),
            ("PKS_AT", ["found active site serine: True, scaffold matched GHGE: True", "Malonyl-CoA specific"], "competent", ()),
            ("PKS_AT", ["found active site serine: False, scaffold matched GHGE: True", "Methylmalonyl-CoA specific"], "degraded", ("AT active-site serine",)),
            ("PKS_AT", ["Neither malonyl-CoA or methylmalonyl-CoA specific"], None, ()),
            ("PKS_DH", ["catalytic triad H,G,P inconclusive"], "not_assessed", ()),
            ("PKS_DH", ["catalytic triad H,G,P found: True"], "competent", ()),
            ("PKS_DH", ["catalytic triad H,G,P found: False"], "degraded", ("DH catalytic triad",)),
            ("PKS_KR", ["catalytic triad S,Y,N found: True", "KR domain putatively catalyzing L-configuration product formation"], "competent", ()),
            ("PKS_KR", ["catalytic triad S,Y,N inconclusive", "KR domain putatively catalyzing D-configuration product formation"], "not_assessed", ()),
            ("PKS_KR", ["KR domain putatively catalyzing D-configuration product formation"], None, ()),
            ("PKS_ER", ["ER configuration inconclusive"], None, ()),
            ("PKS_ER", ["ER domain putatively catalyzing 2S-configuration product formation"], None, ()),
            ("ACP", ["found active site serine: False", "beta-branching ACP"], "degraded", ("ACP phosphopantetheinylation serine",)),
            ("ACP", ["non-beta-branching ACP"], None, ()),
            ("Thioesterase", ["active site serine inconclusive"], "not_assessed", ()),
            ("Thioesterase", ["active site serine present: False"], "degraded", ("TE active-site serine",)),
            ("p450", ["active site cysteine present: True"], None, ()),
            ("p450", ["active site cysteine inconclusive"], None, ()),
        ],
    )
    def test_the_state_of_a_domain_is_the_most_severe_of_its_residue_checks(self, table, domain, sentences, state, lost):
        reading = asf.read_domain(table, domain, sentences)
        assert (reading.state, reading.lost_sites) == (state, lost)
        assert reading.counts_for_integrity is (state is not None)

    def test_the_scaffold_motif_of_a_ks_or_at_sentence_is_a_qualifier_and_never_part_of_the_state(self, table):
        reading = asf.read_domain(table, "PKS_KS", ["found active site cysteine: True, scaffold matched GSSS: False", "found active site histidines: True"])
        qualifiers = asf.integrity_qualifiers(reading, table, "8.0.4", "nrpspksdomains_G1_PKS_KS.1")
        assert reading.state == "competent"
        assert (qualifiers["scaffold_motif"], qualifiers["scaffold_matched"], qualifiers["status"]) == ("GSSS", False, "competent")
        assert [check["state"] for check in qualifiers["checks"]] == ["competent", "competent"]
        at = asf.integrity_qualifiers(asf.read_domain(table, "PKS_AT", ["found active site serine: True, scaffold matched GHGE: False"]), table, "8.0.4", "x")
        assert (at["scaffold_motif"], at["scaffold_matched"]) == ("GHGE", False)
        dh = asf.integrity_qualifiers(asf.read_domain(table, "PKS_DH", ["catalytic triad H,G,P found: False"]), table, "8.0.4", "x")
        assert (dh["scaffold_motif"], dh["scaffold_matched"], dh["lost_essential_sites"]) == (None, None, ["DH catalytic triad"])
        assert qualifiers["message_table"] == {"file": asf.MESSAGES_FILE, "version": table.version, "sha256": table.sha256, "checked_against": "8.0.4"}

    def test_the_severity_order_is_the_policies(self):
        severity = yaml.safe_load((RESOURCES / rc.POLICIES_FILE).read_text())["integrity"]["severity"]
        assert [state for state in severity if state in asf.STATES] == list(asf.STATES)

    @pytest.mark.parametrize(
        ("domain", "sentence"),
        [
            ("PKS_KS", "found active site cysteine: Maybe, scaffold matched GSSS: True"),  # a value the finder never writes
            ("PKS_KS", "found active site cysteine: True, scaffold matched GSSS: True and more"),  # a trailing word
            ("PKS_KS", "found active site cysteine: True, scaffold matched GHGE: True"),  # AT's motif on a KS
            ("PKS_DH", "catalytic triad S,Y,N found: True"),  # a known sentence on the wrong domain
            ("PKS_AT", "Malonyl-CoA specific."),
            ("PKS_KS", "an analysis antiSMASH 8.1 added"),
            ("PKS_FOO", "found active site serine: True"),  # a domain the table lists nothing for
        ],
    )
    def test_a_sentence_the_table_does_not_list_for_its_domain_stops_the_harvest_loudly(self, table, domain, sentence):
        with pytest.raises(asf.UnrecognisedActiveSiteMessage) as refused:
            asf.read_domain(table, domain, ["found active site histidines: True", sentence] if domain == "PKS_KS" else [sentence], where="records[0]", antismash_version="8.9.9")
        text = str(refused.value)
        assert repr(sentence) in text and repr(domain) in text and "records[0]" in text
        assert asf.MESSAGES_FILE in text and "antiSMASH 8.9.9" in text and "T534" not in text and "Nothing is skipped silently" in text

    @pytest.mark.parametrize(
        ("edit", "says"),
        [
            (lambda d: d["domains"]["PKS_KS"][0].update(kind="guess"), "a message and a kind"),
            (lambda d: d["domains"]["PKS_KS"][0].pop("state_from"), "names its site and the placeholder"),
            (lambda d: d["domains"]["PKS_KS"][0].update(state_from="nothing"), "names its site and the placeholder"),
            (lambda d: d["domains"]["PKS_KS"][0]["scaffold"].update(motif=""), "names its motif"),
            (lambda d: d["domains"]["PKS_KS"].append(copy.deepcopy(d["domains"]["PKS_KS"][0])), "listed twice"),
            (lambda d: d["domains"]["PKS_DH"][0].pop("site"), "inconclusive check names its site"),
            (lambda d: d["domains"]["p450"][0].pop("reason"), "states its reason"),
            (lambda d: d["domains"]["PKS_AT"][1].update(state_from="serine"), "only a check has a state_from"),
            (lambda d: d.pop("antismash_version"), "no antismash_version"),
        ],
    )
    def test_a_malformed_table_is_refused(self, edit, says):
        raw = yaml.safe_load(TABLE_FILE.read_text(encoding="utf-8"))
        edit(raw)
        with pytest.raises(ValueError, match=says):
            asf.parse_table(raw, "0" * 64)

    @pytest.mark.integration
    def test_the_table_covers_the_analyses_of_the_installed_antismash(self, table):
        """The finder's ``analysis.py`` (antiSMASH is never imported inside pytest): the analyses of ``run_all_analyses`` are the table's, and every word of each
        table sentence is in the source of the analysis that writes it."""
        import ast

        prefix = os.environ.get("FUNSUITE_ANTISMASH_ENV")
        if not prefix:
            pytest.skip("FUNSUITE_ANTISMASH_ENV is not set (a funsuite setup environment is needed)")
        root = Path(prefix).expanduser()
        root = root.parent if root.name == "bin" else root
        files = sorted(root.glob("lib/python3*/site-packages/antismash/modules/active_site_finder/analysis.py"))
        if not files:
            pytest.skip(f"no antismash/modules/active_site_finder/analysis.py below {root}")
        tree = ast.parse(files[0].read_text(encoding="utf-8"))
        functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
        listed = next(node for node in ast.walk(functions["run_all_analyses"]) if isinstance(node, ast.List))
        assert {element.id for element in listed.elts if isinstance(element, ast.Name)} == ANALYSES
        source = files[0].read_text(encoding="utf-8")
        for message in table.messages():
            body = ast.get_source_segment(source, functions[message.analysis]) or ""
            for word in re.findall(r"[A-Za-z][a-z]{3,}", asf._PLACEHOLDER.sub(" ", message.template)):
                assert word in body, (message.analysis, word)


# --------------------------------------------------------------------------- the harvest


class TestTheHarvest:
    """The trimmed real JSON of NC_007199.1 holds the finder's checks of AFUA_6G13930's KS, AT, DH and KR and two P450 pairings."""

    @pytest.fixture(scope="class")
    def harvested(self, tmp_path_factory):
        sample = _tree(tmp_path_factory.mktemp("asf"))
        return sample, _run(sample)

    def rows(self, sample):
        return [row for row in _table(sample) if row["feature_type"] == "integrity_status"]

    def test_each_checked_domain_with_a_residue_check_gets_one_integrity_row(self, harvested):
        sample, _report = harvested
        rows = self.rows(sample)
        assert {(row["locus_tag"], row["feature_id"]) for row in rows} == {
            ("AFUA_6G13930", "PKS_KS:competent"),
            ("AFUA_6G13930", "PKS_AT:competent"),
            ("AFUA_6G13930", "PKS_DH:degraded"),
            ("AFUA_6G13930", "PKS_KR:not_assessed"),
        }  # the two P450 pairings give none: catalytic_integrity reads PF00067 itself
        for row in rows:
            assert (row["annotator"], row["tool"], row["tool_version"], row["method"]) == (ANNOTATOR, "antiSMASH", "8.0.4", "upstream:antismash-asf@8.0.4")
            assert (row["evidence_class"], row["level_hint"]) == ("rule_based_inference", "E3")
            assert int(row["q_start"]) >= 1 and int(row["q_end"]) > int(row["q_start"])  # the domain's span on the protein, 1-based inclusive

    def test_a_row_says_what_the_finder_said_and_keeps_the_scaffold_apart_from_the_state(self, harvested):
        sample, _report = harvested
        by_id = {row["feature_id"]: json.loads(row["qualifiers"]) for row in self.rows(sample)}
        ks = by_id["PKS_KS:competent"]
        assert (ks["status"], ks["domain"], ks["scaffold_motif"], ks["scaffold_matched"], ks["antismash_version"]) == ("competent", "PKS_KS", "GSSS", True, "8.0.4")
        assert ks["domain_id"] == "nrpspksdomains_AFUA_6G13930_PKS_KS.1" and ks["source"] == asf.ASF_MODULE
        assert [check["message"] for check in ks["checks"]] == [
            "found active site cysteine: True, scaffold matched GSSS: True",
            "found active site histidines: True",
        ]
        dh = by_id["PKS_DH:degraded"]
        assert dh["lost_essential_sites"] == ["DH catalytic triad"] and "degraded_means" in dh
        kr = by_id["PKS_KR:not_assessed"]
        assert kr["predictions"] == ["KR domain putatively catalyzing D-configuration product formation"]
        # the sentences as antiSMASH wrote them stay in the antismash_active_site rows, unchanged by T534
        sites = [row for row in _table(sample) if row["feature_type"] == "antismash_active_site" and row["locus_tag"] == "AFUA_6G13930"]
        assert {row["feature_id"] for row in sites} == {"PKS_KS", "PKS_AT", "PKS_DH", "PKS_KR"}

    def test_the_summary_accounts_for_every_sentence(self, harvested):
        _sample, report = harvested
        summary = _summary(report)["active_site_finder"]
        assert summary["domains_checked"] == 6
        assert summary["sentences_by_kind"] == {"check": 4, "inconclusive": 1, "not_ingested": 2, "prediction": 2}
        assert summary["by_domain"]["PKS_DH"] == {"degraded": 1, "domains": 1} and summary["by_domain"]["p450"] == {"domains": 2}
        assert summary["not_ingested"] == {"p450": 2}
        assert summary["message_table"]["sha256"] == asf.load_table().sha256
        assert _summary(report)["rows_by_feature_type"]["integrity_status"]["gene_rows"] == 4

    def test_the_cache_follows_the_table_and_the_version(self, tmp_path):
        sample = _tree(tmp_path)
        _run(sample)
        parameters = json.loads((sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json").read_text(encoding="utf-8"))["parameters"]
        assert parameters["harvest_version"] == HARVEST_VERSION == "7"
        assert parameters["active_site_messages"] == {"version": asf.load_table().version, "sha256": asf.load_table().sha256}

    def test_an_unrecognised_sentence_fails_the_annotator_and_names_it(self, tmp_path):
        data = _fixture()
        pairings = data["records"][0]["modules"]["antismash.modules.active_site_finder"]["pairings"]
        pairings[0][1].append("found a brand new active site: True")
        sample = _tree(tmp_path, data)
        report = _run(sample)
        run_ = report.tool_runs[0]
        assert run_.status == "failed" and report.status == "no_annotator_run"
        assert "found a brand new active site: True" in run_.reason and "PKS_KS" in run_.reason and asf.MESSAGES_FILE in run_.reason
        assert not any(path.name.startswith(ANNOTATOR) for path in (sample / "bgc_annotate" / "evidence").glob("*.tsv"))

    def test_a_sentence_on_a_gene_outside_the_consolidated_bgcs_is_checked_too(self, tmp_path):
        data = _fixture()
        features = data["records"][0]["features"]
        other = copy.deepcopy(next(f for f in features if f["qualifiers"].get("domain_id") == ["nrpspksdomains_AFUA_6G13930_PKS_DH.1"]))
        other["qualifiers"]["domain_id"] = ["nrpspksdomains_AFUA_6G99999_PKS_DH.1"]
        other["qualifiers"]["locus_tag"] = ["AFUA_6G99999"]
        features.append(other)
        data["records"][0]["modules"]["antismash.modules.active_site_finder"]["pairings"].append(
            ["nrpspksdomains_AFUA_6G99999_PKS_DH.1", ["catalytic triad H,G,P maybe: True"]]
        )
        report = _run(_tree(tmp_path, data))
        assert report.tool_runs[0].status == "failed" and "catalytic triad H,G,P maybe: True" in report.tool_runs[0].reason

    def test_the_vocabulary_gives_the_second_emitter(self):
        emitters = {(e.annotator, e.card) for e in vocabulary().feature_types["integrity_status"].emitters}
        assert emitters == {("catalytic_integrity", "T277"), ("antismash_harvest", "T267")}
        assert tuple(int(part) for part in vocabulary().version.split(".")) >= (1, 19, 0)  # T534 made it 1.19.0; a later card may raise it


# --------------------------------------------------------------------------- reconciliation


def asf_row(domain: str, status: str, gene: str = "G1", **qualifiers) -> AnnotationEvidence:
    """An ``integrity_status`` row as the harvest writes it for the active-site finder (T534)."""
    return ev(
        "antismash_harvest",
        "integrity_status",
        f"{domain}:{status}",
        gene,
        tool="antismash-asf",
        q_start=10,
        q_end=300,
        qualifiers={"status": status, "domain": domain, **qualifiers},
    )


def ks_pks(gene: str = "G1") -> list[AnnotationEvidence]:
    return [ev("antismash_harvest", "antismash_nrps_pks_domain", "PKS_KS", gene, q_start=10, q_end=300), pfam("PF00109", gene)]


class TestReconciliation:
    def test_the_domains_p16_lists_count_toward_the_integrity_of_a_pks_gene(self):
        rows = [*ks_pks(), ref(ec=["2.3.1.-"]), asf_row("PKS_KS", "competent"), asf_row("PKS_AT", "competent")]
        gene = gene_of(run(rows))
        assert (gene.integrity, gene.level, gene.protein_class, gene.integrity_checked) == ("competent", "E1", "polyketide_synthase", True)
        assert not gene.flags

    def test_a_degraded_ks_blocks_e1_and_says_which_domain(self):
        rows = [*ks_pks(), ref(ec=["2.3.1.-"]), asf_row("PKS_KS", "degraded", lost_essential_sites=["KS active-site cysteine"])]
        gene = gene_of(run(rows))
        assert (gene.integrity, gene.level) == ("degraded", "E3")
        assert "not E1: integrity degraded (PKS_KS: an essential residue is lost) (P16)" in gene.summary

    def test_a_degraded_dh_or_kr_is_evidence_and_a_note_and_neither_the_gene_s_label_nor_a_block_on_e1(self):
        rows = [
            *ks_pks(), ref(ec=["2.3.1.-"]), asf_row("PKS_KS", "competent"), asf_row("PKS_AT", "competent"),
            asf_row("PKS_DH", "degraded", lost_essential_sites=["DH catalytic triad"]), asf_row("PKS_KR", "not_assessed"),
        ]
        result = run(rows)
        gene = gene_of(result)
        assert (gene.integrity, gene.level) == ("competent", "E1")
        assert "antiSMASH's active-site finder reads the PKS_DH domain(s) of the gene as degraded (DH catalytic triad not found)" in gene.summary
        assert "P16 counts only PKS_KS, PKS_AT, ACP and Thioesterase toward the gene's integrity and E1" in gene.summary
        dh = next(row for row in rows if row.feature_id == "PKS_DH:degraded")
        assert dh.evidence_id in gene.evidence_ids  # the note's row is cited
        kr_only = gene_of(run([*ks_pks(), ref(ec=["2.3.1.-"]), asf_row("PKS_KR", "degraded")]))
        assert kr_only.level == "E1" and kr_only.integrity == "not_assessed" and kr_only.integrity_checked is False  # no counted domain read the gene

    def test_the_active_site_finder_alone_gives_an_integrity_when_catalytic_integrity_did_not_run(self):
        runs = [done(name) for name in ("antismash_harvest", "interproscan_ingest", "reference_homology")]
        gene = gene_of(run([*ks_pks(), asf_row("PKS_KS", "competent")], tool_runs=runs))
        assert gene.integrity == "competent" and "catalytic_integrity" not in gene.tools_run and "antismash_harvest" in gene.tools_run
        silent = gene_of(run(ks_pks(), tool_runs=runs))
        assert silent.integrity is None  # no row and no integrity annotator: not recorded, as before

    def test_the_rows_of_the_two_sources_are_read_together_and_the_most_severe_decides(self):
        rows = [pfam("PF00891"), ref(ec=["2.1.1.-"]), ev("catalytic_integrity", "integrity_status", "PF00891:competent", heuristic=True), asf_row("PKS_KS", "degraded")]
        assert gene_of(run(rows)).integrity == "degraded"

    @pytest.mark.parametrize(
        ("edit", "says"),
        [
            (("      annotator: antismash_harvest\n      integrity_domains:", "      annotator: no_such_annotator\n      integrity_domains:"), "P16 asf names the annotator"),
            (("[PKS_KS, PKS_AT, ACP, Thioesterase]", "[]"), "P16 asf names the annotator"),
            (("[PKS_KS, PKS_AT, ACP, Thioesterase]", "[PKS_KS, PKS_ZZ]"), "does not know"),
        ],
    )
    def test_a_malformed_asf_block_of_p16_is_refused(self, edit, says):
        text = (RESOURCES / rc.POLICIES_FILE).read_text()
        assert edit[0] in text
        with pytest.raises(rc.ReconciliationResourceError, match=says):
            resources_with(policies=text.replace(*edit, 1))

    def test_the_policies_list_the_chain_building_domains(self):
        policy = rc.load_resources().policy("P16")["asf"]
        assert policy == {"curation_status": "reviewed", "annotator": "antismash_harvest", "integrity_domains": ["PKS_KS", "PKS_AT", "ACP", "Thioesterase"]}
        assert not {"PKS_KR", "PKS_DH"} & set(policy["integrity_domains"])  # reviewed and kept: a reducing domain without its residues changes the product, not the synthase
        assert tuple(int(part) for part in rc.load_resources().versions["policies"].split(".")) >= (1, 33, 0)  # a later card moves it on
