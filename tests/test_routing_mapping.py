"""T228: the approved label mapping as code data (``routing_mapping.py``), and the D8 test that guards it.

``docs/chemical_structure_routing_mapping.md`` is the approved file (the user, 2026-10-08, card T226). These tests

* parse it and require the module to agree with it **row for row** (classes, antiSMASH rules, FunBGCeX labels, f-BGM
  families, the G3 lists);
* check that every rule of a committed snapshot of antiSMASH 8.0.4's rule files, every FunBGCeX 1.0.1 label and every
  f-BGM family is **classified**, none on ``OTHER`` (decision D8, item 7: this replaces "fail the build on a rule missing");
* check the G3 lists are as approved (which entries are active, inactive, excluded or unlisted).

The unit tier needs neither antiSMASH, FunBGCeX nor f-BGM: the snapshots are ``tests/fixtures/routing/*.txt``. The integration twin compares the snapshots
with the installed tools' own files (never importing a tool) and the active accessions with the shipped
KnownClusterBlast database; it skips naming what is missing.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from funsuite_bgc_np import routing_mapping as mapping

REPO = Path(__file__).resolve().parent.parent
APPROVED_FILE = REPO / mapping.MAPPING_SOURCE
FIXTURES = Path(__file__).parent / "fixtures" / "routing"

_ROW = re.compile(r"^\| (AS-\d{3}|FB-\d{2}|FG-\d{2}|CC-\d{2}|IT-\d{2}|FBGC-\d{2}) \|")
_TICKS = re.compile(r"`([^`]+)`")


def approved_rows() -> dict[str, list[str]]:
    """Every table row of the approved file by row id (the first table that holds the id)."""
    rows: dict[str, list[str]] = {}
    for line in APPROVED_FILE.read_text(encoding="utf-8").splitlines():
        match = _ROW.match(line)
        if not match:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split(" | ")]
        if match.group(1).startswith("CC-") and len(cells) != 10:
            continue  # the closing "Counts per canonical class" table repeats the CC ids with 6 cells
        rows.setdefault(match.group(1), cells)
    return rows


def approved_counts() -> dict[str, tuple[int, int, int]]:
    """The approved file's closing table: class name -> (antiSMASH, FunBGCeX, f-BGM) rows."""
    counts: dict[str, tuple[int, int, int]] = {}
    for line in APPROVED_FILE.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\| CC-\d{2} \| `(\w+)` \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$", line)
        if match:
            counts[match.group(1)] = (int(match.group(2)), int(match.group(3)), int(match.group(4)))
    return counts


def snapshot(name: str) -> list[str]:
    lines = (FIXTURES / name).read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line and not line.startswith("#")]


ROWS = approved_rows()


def test_the_approved_file_has_the_rows_the_module_mirrors():
    kinds = {prefix: sum(1 for row_id in ROWS if row_id.startswith(prefix)) for prefix in ("CC-", "AS-", "FB-", "FG-", "IT-", "FBGC-")}
    assert kinds == {"CC-": 26, "AS-": 103, "FB-": 32, "FG-": 8, "IT-": 14, "FBGC-": 11}
    assert len(mapping.CLASSES) == 26
    assert len(mapping.ANTISMASH_RULES) == 103
    assert len(mapping.FUNBGCEX_LABELS) == 32
    assert len(mapping.FBGM_LABELS) == 8  # the 7 families and `Other`
    assert len(mapping.ITERATIVE_NRPS_MIBIG) == 14
    assert len(mapping.ITERATIVE_NRPS_FUNBGCS) == 11


def test_the_classes_agree_with_the_approved_table_row_for_row():
    for cls in mapping.CLASSES:
        cells = ROWS[cls.row_id]
        assert _TICKS.search(cells[1]).group(1) == cls.name, cls.row_id
        assert (cells[3] == "yes") == cls.scaffold, cls.row_id
        assert cells[4].startswith(cls.route), (cls.row_id, cells[4])
        assert cls.route in mapping.ROUTES
    # the two classes whose route needs more than the class say so in the approved cell
    assert "G1-G6" in ROWS["CC-01"][4] and mapping.class_of("NRPS_MODULAR").condition == mapping.CONDITION_GATES
    assert "precursor ORF" in ROWS["CC-17"][4] and mapping.class_of("RIPP_FUNGAL").condition == mapping.CONDITION_PRECURSOR
    assert [c.name for c in mapping.CLASSES if c.condition] == ["NRPS_MODULAR", "RIPP_FUNGAL"]
    # the non-scaffold classes are exactly those the approved text names (section e), plus the safety net
    assert {c.name for c in mapping.CLASSES if not c.scaffold} == {
        "TERPENE_PRECURSOR",
        "INDOLE_DMATS",
        "PT_TAILORING",
        "PRIMARY_OR_ACCESSORY",
        "NO_CORE",
        "OTHER",
    }


def test_the_label_rows_agree_with_the_approved_file_row_for_row():
    levels = {"(strict)": mapping.LEVEL_STRICT, "(relaxed)": mapping.LEVEL_RELAXED, "(loose-only": mapping.LEVEL_LOOSE}
    for row in mapping.ANTISMASH_RULES:
        cells = ROWS[row.row_id]
        assert _TICKS.search(cells[1]).group(1) == row.label, row.row_id
        assert row.level == next(level for token, level in levels.items() if token in cells[1]), row.row_id
        assert row.classes == tuple(_TICKS.findall(cells[3])), row.row_id
        assert row.tool == mapping.TOOL_ANTISMASH
    for rows, tool in ((mapping.FUNBGCEX_LABELS, mapping.TOOL_FUNBGCEX), (mapping.FBGM_LABELS, mapping.TOOL_FBGM)):
        for row in rows:
            cells = ROWS[row.row_id]
            assert _TICKS.search(cells[1]).group(1) == row.label, row.row_id
            assert row.classes == tuple(_TICKS.findall(cells[3])), row.row_id
            assert row.tool == tool and row.level is None
    # every class a row names is a class of the table
    for rows in mapping.LABELS.values():
        for row in rows:
            assert all(name in mapping.CLASS_BY_NAME for name in row.classes), row.row_id


def test_the_rows_per_class_equal_the_approved_count_table():
    counts = approved_counts()
    assert set(counts) == set(mapping.CLASS_BY_NAME)
    for name in mapping.CLASS_BY_NAME:
        found = tuple(sum(1 for row in mapping.LABELS[tool] if row.classes[0] == name) for tool in mapping.ROUTING_TOOLS)
        # `isocyanide-nrp` names two classes (ICS, then NRPS_LIKE); the approved count table counts it under the first
        assert found == counts[name], name


def test_the_route_of_a_label_row_follows_the_route_of_its_class():
    """The approved route cell of a label row starts with the route of its (first) class; the one row whose cell
    differs is NRP-metallophore, an NRPS_MODULAR that fails gate G3 by its label (item 13)."""
    for tool in mapping.ROUTING_TOOLS:
        for row in mapping.LABELS[tool]:
            cell = ROWS[row.row_id][4]
            expected = mapping.class_of(row.classes[0]).route
            if row.row_id == "AS-022":
                assert cell.startswith("B_HOMOLOGY") and "G3 fails by label" in cell
            else:
                assert cell.startswith(expected), (row.row_id, cell, expected)


def test_the_tool_names_are_the_ones_the_evidence_reader_writes():
    from funsuite_bgc_np import routing_evidence

    assert (mapping.TOOL_ANTISMASH, mapping.TOOL_FUNBGCEX, mapping.TOOL_FBGM) == (
        routing_evidence.TOOL_ANTISMASH,
        routing_evidence.TOOL_FUNBGCEX,
        routing_evidence.TOOL_FBGM,
    )


# --- D8: every label of the locked vocabularies is classified ---------------------------------------------------------


def test_every_antismash_rule_of_the_committed_snapshot_is_classified_and_none_is_other():
    rules = [line.split("\t") for line in snapshot("antismash_8.0.4_rules.txt")]
    assert len(rules) == 103
    assert {level for _, level in rules} == {"strict", "relaxed", "loose"}
    assert [sum(1 for _, level in rules if level == lv) for lv in ("strict", "relaxed", "loose")] == [90, 7, 6]
    for rule, level in rules:
        row = mapping.classify_label(mapping.TOOL_ANTISMASH, rule)
        assert row is not None, f"antiSMASH rule {rule!r} is not classified: add a row to the approved mapping (decision D8)"
        assert row.label == rule, rule  # found as written, not through the folded fallback
        assert row.level == level, (rule, row.level, level)
        assert "OTHER" not in row.classes, rule
    assert {row.label for row in mapping.ANTISMASH_RULES} == {rule for rule, _ in rules}


def test_every_funbgcex_label_is_classified_and_none_is_other():
    labels = snapshot("funbgcex_1.0.1_labels.txt")
    assert len(labels) == 32
    for label in labels:
        row = mapping.classify_label(mapping.TOOL_FUNBGCEX, label)
        assert row is not None and row.label == label, f"FunBGCeX label {label!r} is not classified"
        assert "OTHER" not in row.classes, label
    assert {row.label for row in mapping.FUNBGCEX_LABELS} == set(labels)


def test_every_fbgm_family_and_other_is_classified_and_none_is_other():
    labels = snapshot("fbgm_families.txt")
    assert len(labels) == 8 and labels[-1] == "Other"
    for label in labels:
        row = mapping.classify_label(mapping.TOOL_FBGM, label)
        assert row is not None and row.label == label, f"f-BGM family {label!r} is not classified"
        assert "OTHER" not in row.classes, label
    assert mapping.classify_label(mapping.TOOL_FBGM, "Other").classes == ("NO_CORE",)
    assert {row.label for row in mapping.FBGM_LABELS} == set(labels)


def test_a_label_the_table_does_not_have_is_not_classified_never_guessed():
    assert mapping.classify_label(mapping.TOOL_ANTISMASH, "a-new-rule-of-a-later-antismash") is None
    assert mapping.classify_label(mapping.TOOL_FUNBGCEX, "TC (NewCyclase)") is None
    assert mapping.classify_label("CoreFinder", "NRP") is None  # CoreFinder is a vote, not a routing tool
    assert mapping.classify_label(mapping.TOOL_FBGM, "") is None
    # a tool's label is looked up as written first, then folded (case, white space), and only inside its own tool
    assert mapping.classify_label(mapping.TOOL_FUNBGCEX, "tc  (shc/osc)").label == "TC (SHC/OSC)"
    assert mapping.classify_label(mapping.TOOL_FUNBGCEX, "NRPS-like").classes == ("NRPS_LIKE",)
    assert mapping.classify_label(mapping.TOOL_ANTISMASH, "ics") is None
    # `PKS-like` is two different things in two tools (the approved file's NM-1)
    assert mapping.classify_label(mapping.TOOL_ANTISMASH, "PKS-like").classes == ("PKS_BACTERIAL_TYPE",)
    assert mapping.classify_label(mapping.TOOL_FUNBGCEX, "PKS-like").classes == ("PKS_T1_UNRESOLVED",)


def test_the_answers_of_the_approval_are_in_the_table():
    """A spot check of the decided rows, by the approval item they implement."""
    lookup = lambda tool, label: mapping.classify_label(tool, label).classes  # noqa: E731
    a, f, g = mapping.TOOL_ANTISMASH, mapping.TOOL_FUNBGCEX, mapping.TOOL_FBGM
    assert lookup(a, "indole") == lookup(f, "PT (DMATS)") == ("INDOLE_DMATS",)  # item 18
    assert lookup(a, "terpene-precursor") == lookup(f, "PPPS") == lookup(g, "PPPS") == ("TERPENE_PRECURSOR",)  # item 20
    assert lookup(f, "PT (UbiA)") == lookup(f, "PT (PaxC)") == lookup(f, "PT (CosA)") == lookup(g, "PT") == ("PT_TAILORING",)  # item 21
    assert lookup(a, "CDPS") == lookup(a, "fungal_CDPS") == lookup(a, "RCDPS") == lookup(f, "RCDPS") == ("CDPS",)  # item 22
    assert lookup(a, "phosphonate") == lookup(a, "phosphonate-like") == lookup(f, "PEPM") == ("PHOSPHONATE",)  # item 23
    assert lookup(a, "NAPAA") == lookup(f, "ePLS") == ("NRPS_ITERATIVE",)  # item 24
    assert lookup(a, "nitropropanoic_acid") == lookup(a, "cytokinin") == ("OTHER_FUNGAL_REPORTED",)  # item 25
    for rule in ("fatty_acid", "lysine", "quinone_isoprenoid_chain", "halogenated", "saccharide"):  # item 26
        assert lookup(a, rule) == ("PRIMARY_OR_ACCESSORY",)
    assert lookup(a, "RiPP-like") == ("RIPP_BACTERIAL_TYPE",)  # item 27
    assert lookup(a, "fungal-RiPP") == lookup(a, "fungal-RiPP-like") == lookup(f, "RiPP PP") == ("RIPP_FUNGAL",)  # item 28
    assert lookup(a, "PKS-like") == ("PKS_BACTERIAL_TYPE",)  # item 29
    assert lookup(a, "betalactone") == ("OTHER_BACTERIAL_TYPE",)  # item 19
    assert lookup(a, "isocyanide-nrp") == ("ICS", "NRPS_LIKE")
    assert mapping.class_of("NRPS_MODULAR").route == mapping.ROUTES[0]
    # item 19: the bacterial-type rules that fire in a fungal genome are REVIEW. The approved file counts 65 of them
    # (one NRPS-adjacent, 30 RiPP, 34 other-pathway: Q10) besides `RiPP-like` (Q18, item 27) and the 12 PKS rules (the card's
    # PKS_BACTERIAL_TYPE, with `PKS-like`, Q20, item 29).
    by_class = {
        name: [row.label for row in mapping.ANTISMASH_RULES if row.classes[0] == name]
        for name in ("NRPS_BACTERIAL_TYPE", "RIPP_BACTERIAL_TYPE", "OTHER_BACTERIAL_TYPE", "PKS_BACTERIAL_TYPE")
    }
    assert {name: len(rules) for name, rules in by_class.items()} == {
        "NRPS_BACTERIAL_TYPE": 1,
        "RIPP_BACTERIAL_TYPE": 31,
        "OTHER_BACTERIAL_TYPE": 34,
        "PKS_BACTERIAL_TYPE": 12,
    }
    assert 1 + (31 - 1) + 34 == 65 and "RiPP-like" in by_class["RIPP_BACTERIAL_TYPE"] and "PKS-like" in by_class["PKS_BACTERIAL_TYPE"]
    assert all(mapping.class_of(name).route == "REVIEW" and mapping.class_of(name).scaffold for name in by_class)


# --- the G3 lists -----------------------------------------------------------------------------------------------------


def test_the_g3_mibig_list_is_as_approved():
    by_id = {entry.row_id: entry for entry in mapping.ITERATIVE_NRPS_MIBIG}
    cells = {row_id: ROWS[row_id] for row_id in by_id}
    for row_id, entry in by_id.items():
        assert tuple(re.findall(r"BGC\d{7}", cells[row_id][4])) == entry.accessions, row_id
        assert entry.in_shipped_database == cells[row_id][5].startswith("yes"), row_id
        assert all(re.fullmatch(r"BGC\d{7}", acc) for acc in entry.accessions)  # bare: no .N version suffix
    active = {row_id for row_id, entry in by_id.items() if entry.active}
    assert active == {f"IT-0{n}" for n in range(1, 8)}  # item 15: IT-05, IT-06, IT-07 (proposed) are in
    assert {row_id for row_id, entry in by_id.items() if entry.status == mapping.STATUS_INACTIVE} == {"IT-08", "IT-09", "IT-10"}  # item 16
    assert {row_id for row_id, entry in by_id.items() if entry.status == mapping.STATUS_EXCLUDED} == {"IT-11", "IT-12"}  # item 17
    assert {row_id for row_id, entry in by_id.items() if entry.status == mapping.STATUS_NOT_LISTED} == {"IT-13", "IT-14"}
    assert by_id["IT-13"].accessions == by_id["IT-14"].accessions == ()
    assert by_id["IT-08"].accessions == ("BGC0002884",) and by_id["IT-09"].accessions == ("BGC0003130",)
    assert by_id["IT-10"].accessions == ("BGC0003047",)
    assert by_id["IT-11"].accessions == ("BGC0000900",) and by_id["IT-12"].accessions == ("BGC0000901",)
    assert by_id["IT-07"].accessions == ("BGC0001250", "BGC0001251")
    assert by_id["IT-05"].confidence == by_id["IT-06"].confidence == by_id["IT-07"].confidence == "proposed"
    assert mapping.active_mibig_accessions() == {
        "BGC0000342", "BGC0000313", "BGC0000312", "BGC0002174", "BGC0001249", "BGC0002710", "BGC0001250", "BGC0001251",
    }
    # an active entry is in the shipped database; an inactive one is not (that is why it is inactive)
    assert all(entry.in_shipped_database for entry in by_id.values() if entry.active)
    assert not any(entry.in_shipped_database for entry in by_id.values() if entry.status == mapping.STATUS_INACTIVE)
    # every entry that cites a source cites a PubMed id or a DOI
    assert all(entry.references for entry in by_id.values() if entry.row_id != "IT-11")


def test_the_g3_funbgcs_list_is_as_approved():
    entries = {entry.row_id: entry for entry in mapping.ITERATIVE_NRPS_FUNBGCS}
    for row_id, entry in entries.items():
        assert ROWS[row_id][1] == entry.funbgcs_id
        assert re.fullmatch(r"FBGC\d{5}", entry.funbgcs_id)
    assert mapping.active_funbgcs_ids() == {
        "FBGC00379", "FBGC00384", "FBGC00075", "FBGC00391", "FBGC00390", "FBGC00374", "FBGC00373", "FBGC00604", "FBGC00613", "FBGC00614",
    }
    assert entries["FBGC-08"].funbgcs_id == "FBGC00372" and not entries["FBGC-08"].active  # SidA only: no NRPS, item 14
    assert entries["FBGC-06"].funbgcs_id == "FBGC00374" and entries["FBGC-06"].active  # SidD
    assert len({entry.funbgcs_id for entry in entries.values()}) == 11


def test_the_label_nominator_of_g3_is_a_row_of_the_table():
    assert mapping.G3_LABEL_NOMINATORS == ((mapping.TOOL_ANTISMASH, "NRP-metallophore"),)
    row = mapping.classify_label(*mapping.G3_LABEL_NOMINATORS[0])
    assert row is not None and row.row_id == "AS-022" and row.classes == ("NRPS_MODULAR",)


def test_the_digests_are_hex_stable_and_cover_both_tables():
    assert re.fullmatch(r"[0-9a-f]{64}", mapping.MAPPING_SHA256)
    assert re.fullmatch(r"[0-9a-f]{64}", mapping.ITERATIVE_LIST_SHA256)
    assert mapping.MAPPING_SHA256 != mapping.ITERATIVE_LIST_SHA256
    assert mapping._digest({"a": 1}) == mapping._digest({"a": 1}) != mapping._digest({"a": 2})


# --- integration: the installed tools and the shipped database ---------------------------------------------------------


def _prefix(variable: str) -> Path:
    raw = os.environ.get(variable)
    if not raw:
        pytest.skip(f"{variable} is not set (a funsuite setup environment is needed)")
    prefix = Path(raw).expanduser()
    return prefix.parent if prefix.name == "bin" else prefix


@pytest.mark.integration
def test_the_snapshot_of_antismash_rules_is_the_installed_antismash_rule_files():
    """Read-only: the three rule files of the installed antiSMASH, never an import of it (it cannot be imported in pytest)."""
    prefix = _prefix("FUNSUITE_ANTISMASH_ENV")
    found = sorted(prefix.glob("lib/python3*/site-packages/antismash/detection/hmm_detection/cluster_rules"))
    if not found:
        pytest.skip(f"no antismash/detection/hmm_detection/cluster_rules below {prefix}")
    live: dict[str, str] = {}
    for level in ("strict", "relaxed", "loose"):
        for line in (found[0] / f"{level}.txt").read_text(encoding="utf-8").splitlines():
            match = re.match(r"^RULE\s+(\S+)", line)
            if match:
                live[match.group(1)] = level
    pinned = dict(line.split("\t") for line in snapshot("antismash_8.0.4_rules.txt"))
    assert live == pinned, (
        "the installed antiSMASH's rules differ from the pinned 8.0.4 snapshot: "
        f"new {sorted(set(live) - set(pinned))}, gone {sorted(set(pinned) - set(live))}; extend the approved mapping (decision D8)"
    )
    for rule in live:
        assert mapping.classify_label(mapping.TOOL_ANTISMASH, rule) is not None, rule


@pytest.mark.integration
def test_the_funbgcex_snapshot_is_the_installed_funbgcex_vocabulary():
    prefix = _prefix("FUNSUITE_FUNBGCEX_ENV")
    found = sorted(prefix.glob("lib/python3*/site-packages/funbgcex/BGfinder.py"))
    if not found:
        pytest.skip(f"no funbgcex/BGfinder.py below {prefix}")
    block = re.search(r"preference = \{(.*?)\}", found[0].read_text(encoding="utf-8"), re.S)
    assert block, "BGfinder.py has no 'preference' dict any more: the vocabulary moved"
    ranked = [label for label, _ in sorted(re.findall(r'"([^"]+)":(\d+)', block.group(1)), key=lambda kv: int(kv[1]))]
    assert ranked == snapshot("funbgcex_1.0.1_labels.txt")
    for label in ranked:
        assert mapping.classify_label(mapping.TOOL_FUNBGCEX, label) is not None, label


@pytest.mark.integration
def test_the_fbgm_snapshot_is_the_installed_fbgm_family_list():
    from funsuite_bgc_np.fbgm import find_fbgm_script

    try:
        script = find_fbgm_script()
    except RuntimeError as exc:
        pytest.skip(f"f-BGM is not installed: {exc}")
    match = re.search(r'--pred_score_threshold_core_enzyme",type=[^,]+,default="([^"]+)"', script.read_text(encoding="utf-8"))
    assert match, "f-bgm.py has no --pred_score_threshold_core_enzyme default any more: the families moved"
    families = [pair.split("=")[0] for pair in match.group(1).split()]
    assert [*families, "Other"] == snapshot("fbgm_families.txt")


@pytest.mark.integration
def test_every_active_accession_exists_in_the_shipped_knownclusterblast_database():
    from funsuite_bgc_np.mibig_blast import find_mibig_database

    try:
        _dmnd, _fasta, clusters = find_mibig_database()
    except FileNotFoundError as exc:
        pytest.skip(f"the KnownClusterBlast database is not installed: {exc}")
    shipped = {line.split("\t", 1)[0].split(".", 1)[0] for line in clusters.read_text(encoding="utf-8").splitlines() if line}
    missing = sorted(mapping.active_mibig_accessions() - shipped)
    assert not missing, f"active accessions {missing} are not in {clusters}: a matched accession must be able to appear in a hit"
    still_pending = [
        acc
        for entry in mapping.ITERATIVE_NRPS_MIBIG
        if entry.status == mapping.STATUS_INACTIVE
        for acc in entry.accessions
        if acc in shipped
    ]
    assert not still_pending, f"{still_pending} are in the shipped database now: activate them (item 16)"
