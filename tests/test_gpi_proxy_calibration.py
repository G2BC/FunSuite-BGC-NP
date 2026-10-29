"""T481: the maintainer script that calibrates the GPI proxy (``tests/benchmark/gpi_proxy_calibration.py``).

Its reference set is built from a UniProt flat file by rules this file pins on a SYNTHETIC file (one entry per case, each
saying what it is); the DeepLoc run itself is the maintainer's (hours of a licensed model: ``docs/bgc_annotate.md`` §14.10),
so nothing here runs DeepLoc. The statistics are :mod:`gpi_proxy`'s and are tested in ``test_annotation_secretion.py``.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent / "benchmark" / "gpi_proxy_calibration.py"


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("gpi_proxy_calibration_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def entry(
    accession: str,
    *,
    sequence: str = "MKLLAVAVVAAAAGSLSAQQ",
    signal: bool = True,
    gpi_feature: str | None = None,
    transmem: bool = False,
    location: str | None = "Secreted {ECO:0000269|PubMed:1}.",
    fragment: bool = False,
    integrated: str = "01-JAN-1991",
) -> str:
    lines = [
        f"ID   {accession}_TEST      Reviewed;         {len(sequence)} AA.",
        f"AC   {accession};",
        f"DT   {integrated}, integrated into UniProtKB/Swiss-Prot.",
        "DE   RecName: Full=A test protein;",
    ]
    if fragment:
        lines.append("DE   Flags: Fragment;")
    if location:
        lines.append(f"CC   -!- SUBCELLULAR LOCATION: {location}")
    if signal:
        lines += ["FT   SIGNAL          1..19", '''FT                   /evidence="ECO:0000255"''']
    if transmem:
        lines += ["FT   TRANSMEM        30..50", '''FT                   /note="Helical"''']
    if gpi_feature is not None:
        lines += [
            "FT   LIPID           20",
            '''FT                   /note="GPI-anchor amidated alanine"''',
            f'''FT                   /evidence="{gpi_feature}"''',
        ]
    lines += [f"SQ   SEQUENCE   {len(sequence)} AA;  1000 MW;  0000000000000000 CRC64;", f"     {sequence}", "//"]
    return "\n".join(lines) + "\n"


def flat_file(*entries: str) -> list[str]:
    return "".join(entries).splitlines(keepends=True)


CASES = {
    "A_CARD": entry("PA0001", gpi_feature="ECO:0000269|PubMed:123", location="Cell membrane {ECO:0000269}; Lipid-anchor, GPI-anchor {ECO:0000269|PubMed:1}."),
    "B_EXT": entry("PB0001", gpi_feature="ECO:0000255", location="Cell membrane {ECO:0000255}; Lipid-anchor, GPI-anchor {ECO:0000269|PubMed:9}."),
    "C_PREDICTED": entry("PC0001", gpi_feature="ECO:0000255", location="Cell membrane {ECO:0000255}; Lipid-anchor, GPI-anchor {ECO:0000255}."),
    "D_NEG1": entry("PD0001"),
    "D_NEG2": entry("PD0002", sequence="MKKLLAVAVVAAAAGSLSAQQAAA"),
    "E_TRANSMEM": entry("PE0001", transmem=True),
    "F_FRAGMENT": entry("PF0001", fragment=True),
    "G_NO_SIGNAL": entry("PG0001", signal=False),
    "H_LIPID_TEXT": entry("PH0001", location="Secreted {ECO:0000269|PubMed:1}; Lipid-anchor {ECO:0000255}."),
    "I_CELL_WALL_ONLY": entry("PI0001", location="Cell wall {ECO:0000269|PubMed:1}."),
    "J_PREDICTED_SECRETED": entry("PJ0001", location="Secreted {ECO:0000255}."),
    "K_AFTER_TRAINING": entry("PK0001", integrated="05-MAR-2023"),
}


class TestTheReferenceSet:
    def test_each_case_is_what_the_rules_say(self, script):
        got = {}
        for name, text in CASES.items():
            [parsed] = list(script.parse_entries(flat_file(text)))
            got[name] = script.classify(parsed)[0]
        assert got == {
            "A_CARD": "positive_card",
            "B_EXT": "positive_extended",
            "C_PREDICTED": None,  # a GPI anchor nobody showed: neither a positive nor a clean negative
            "D_NEG1": "negative",
            "D_NEG2": "negative",
            "E_TRANSMEM": None,
            "F_FRAGMENT": None,
            "G_NO_SIGNAL": None,
            "H_LIPID_TEXT": None,
            "I_CELL_WALL_ONLY": None,
            "J_PREDICTED_SECRETED": None,  # secretion nobody showed
            "K_AFTER_TRAINING": "negative",
        }

    def test_the_card_positives_are_a_subset_of_the_extended_set_and_the_pool_is_counted(self, script):
        selection = script.build_reference_set(script.parse_entries(flat_file(*CASES.values())), negatives=0, seed=1)
        assert [e.accession for e in selection["positives_card"]] == ["PA0001"]
        assert [e.accession for e in selection["positives_extended_only"]] == ["PB0001"]
        assert selection["negative_pool"] == 3 and [e.accession for e in selection["negatives"]] == ["PD0001", "PD0002", "PK0001"]

    def test_the_negative_sample_is_seeded_sorted_and_never_larger_than_the_pool(self, script):
        entries = list(script.parse_entries(flat_file(*CASES.values())))
        first = script.build_reference_set(entries, negatives=2, seed=481)
        again = script.build_reference_set(entries, negatives=2, seed=481)
        assert [e.accession for e in first["negatives"]] == [e.accession for e in again["negatives"]] and len(first["negatives"]) == 2
        assert [e.accession for e in first["negatives"]] == sorted(e.accession for e in first["negatives"])
        assert first["negative_pool"] == 3
        assert len(script.build_reference_set(entries, negatives=99, seed=1)["negatives"]) == 3  # more than the pool: the pool

    def test_the_entry_carries_what_the_set_reads(self, script):
        [parsed] = list(script.parse_entries(flat_file(CASES["A_CARD"])))
        assert (parsed.accession, parsed.entry_name, parsed.integrated, parsed.fragment) == ("PA0001", "PA0001_TEST", "1991-01", False)
        assert parsed.sequence == "MKLLAVAVVAAAAGSLSAQQ" and parsed.has("SIGNAL") and not parsed.has("TRANSMEM")
        [late] = list(script.parse_entries(flat_file(CASES["K_AFTER_TRAINING"])))
        assert late.integrated == "2023-03" and late.integrated > script.TRAINING_CUTOFF

    def test_the_gpi_evidence_must_sit_on_the_term_itself(self, script):
        names = script.location_names_gpi_experimentally
        assert names("Cell membrane {ECO:0000269}; Lipid-anchor, GPI-anchor {ECO:0000269|PubMed:1}.")
        assert not names("Cell membrane {ECO:0000269}; Lipid-anchor, GPI-anchor {ECO:0000255}.")  # the neighbour's evidence is not the anchor's
        assert not names("Secreted {ECO:0000269}.")


class TestTheStatisticsOfTheScript:
    def test_the_counts_follow_the_roles_and_the_calls(self, script):
        roles = {"p1": "positive", "p2": "positive", "p3": "positive", "n1": "negative", "n2": "negative", "n3": "negative", "n4": "negative"}
        called = {"p1": True, "p2": True, "p3": False, "n1": True, "n2": False, "n3": False, "n4": False}
        result = script.scored(roles, called, roles, weight=2.0)
        assert (result["tp"], result["fn"], result["fp"], result["tn"]) == (2, 1, 1, 3)
        assert result["sensitivity"]["estimate"] == round(2 / 3, 6) and result["specificity"]["estimate"] == 0.75
        assert result["ppv_unweighted"]["estimate"] == round(2 / 3, 6) and result["ppv"]["estimate"] == 0.5  # 2 / (2 + 1 * 2)
        assert (result["positives"], result["negatives"]) == (3, 4)

    def test_the_prevalence_ppv_of_a_set(self, script):
        entry_ = {"sensitivity": {"estimate": 0.9}, "specificity": {"estimate": 0.98}}
        assert script.prevalence_ppv(entry_, 0.05) == round(0.9 * 0.05 / (0.9 * 0.05 + 0.02 * 0.95), 4)
        assert script.prevalence_ppv({"sensitivity": {"estimate": None}, "specificity": {"estimate": 0.9}}, 0.1) is None


class TestTheMemoryWatchdog:
    def test_it_sums_the_descendants_and_kills_them_above_the_limit_never_the_root(self, script):
        root = subprocess.Popen(["sh", "-c", "sleep 60 & wait"])
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                total, pids = script.MemoryWatchdog.descendants_rss(root.pid)
                if pids:
                    break
                time.sleep(0.05)
            assert pids and total > 0 and root.pid not in pids
            watchdog = script.MemoryWatchdog(limit_bytes=1, interval=0.05, root_pid=root.pid)
            watchdog.start()
            watchdog.join(10)
            assert watchdog.tripped is True and watchdog.peak > 1
            assert root.wait(timeout=10) is not None  # the sleep died, so `wait` returned and the root ended on its own
        finally:
            root.kill()
            root.wait()

    def test_below_the_limit_it_only_measures(self, script):
        root = subprocess.Popen(["sh", "-c", "sleep 2 & wait"])
        try:
            watchdog = script.MemoryWatchdog(limit_bytes=10**12, interval=0.05, root_pid=root.pid)
            watchdog.start()
            time.sleep(0.5)
            watchdog.stop()
            watchdog.join(5)
            assert watchdog.tripped is False and watchdog.peak > 0 and root.poll() is None
        finally:
            root.kill()
            root.wait()
