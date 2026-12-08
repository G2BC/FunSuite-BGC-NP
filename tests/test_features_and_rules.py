"""``docs/features_and_rules.md`` states what the code does: every number it writes as a constant is the code's.

The document is the official reference of the features and the rules by which FunSuite-BGC-NP decides. A reader trusts its numbers, so
each one is written as a token ``<section>.<key> = <value>`` (``TOOL_DEFAULTS``), ``timeouts.<tool> = value`` (``TOOL_TIMEOUTS_MIN``) or
``policies:<policy>.<path> = value`` (``annotation_policies.yaml``), and these tests read every such token and compare it with the code.
A number that only the web app holds (the break of a strip of measured values, the page of a table) is written ``web:<module>.<NAME> = <value>`` and read from the
``export const <NAME> = <value>;`` of ``web/src/utils/<module>.ts``. They also keep the document's shape: unique rule ids that every reference resolves to, no task or card number, no repeated heading, and
the release pins and counts it states.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest
import yaml

from funsuite_bgc_np import enzyme_db, go_db, kofamscan, merops_db, refhits_db, taxdump_db, tcdb_db
from funsuite_bgc_np.bgc_annotate.annotator import default_annotator_names
from funsuite_bgc_np.defaults import TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.gene_prediction import evidence_sets

REPO_ROOT = Path(__file__).resolve().parents[1]
DOC = REPO_ROOT / "docs" / "features_and_rules.md"
RESOURCES = REPO_ROOT / "src" / "funsuite_bgc_np" / "resources"
WEB_UTILS = REPO_ROOT / "web" / "src" / "utils"

#: The rule-id families, one per step (and the cross-cutting and web families).
RULE_ID = r"(?:GP|BM|BA|VX|RS|CS|CJ|CC|BP|X|N|WB)-\d+"
#: A constant written in the document: ``<section>.<key> = <value>``, or ``web:<module>.<NAME> = <value>`` for a number of the web app.
#: A policy is named by its id (``policies:P10.core_call_prevails``), which starts with a capital letter.
CONSTANT = re.compile(
    r"`((?:policies:[A-Za-z_][A-Za-z_0-9]*|[a-z_][a-z_0-9]*)(?:\.[A-Za-z_0-9]+)+|web:[A-Za-z0-9]+\.[A-Z][A-Z0-9_]*) = ([^`]+)`"
)
#: Nothing in a user-facing document names a task, a card or a board decision.
FORBIDDEN = re.compile(r"\bT\d{2,4}\b|\b[Cc]ards?\b|\b[Tt]asks?\b|[Bb]oard decision|\b[Dd]ecision \d+")


def _text() -> str:
    return DOC.read_text(encoding="utf-8")


def _literal(raw: str):
    """The value a token writes: a Python or JSON literal."""
    raw = raw.strip()
    try:
        return ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        return json.loads(raw)


def _resolve(path: str):
    """The value of ``section.key`` in the code (a ``KeyError`` when the document names something that does not exist)."""
    if path.startswith("web:"):
        module, name = path[len("web:"):].split(".")
        source = (WEB_UTILS / f"{module}.ts").read_text(encoding="utf-8")
        found = re.search(rf"^export const {name}(?::\s*[A-Za-z]+)?\s*=\s*([^;]+);", source, flags=re.MULTILINE)
        if found is None:
            raise KeyError(f"web/src/utils/{module}.ts has no `export const {name} = <literal>;`")
        return _literal(found.group(1))
    if path.startswith("policies:"):
        node = yaml.safe_load((RESOURCES / "annotation_policies.yaml").read_text(encoding="utf-8"))["policies"]
        parts = path[len("policies:"):].split(".")
    elif path.startswith("timeouts."):
        return TOOL_TIMEOUTS_MIN[path.split(".", 1)[1]]
    else:
        node = TOOL_DEFAULTS
        parts = path.split(".")
    for part in parts:
        node = node[part]
    return node


def _same(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-12 * max(1.0, abs(a), abs(b))
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b, strict=True))
    return a == b


def test_the_document_states_its_constants():
    tokens = CONSTANT.findall(_text())
    assert len(tokens) >= 150, f"the scan found only {len(tokens)} constants: has the token format changed?"
    # The constants of the annotation policies are read too (a policy id starts with a capital letter).
    stated = {path for path, _ in tokens if path.startswith("policies:")}
    assert len(stated) >= 25 and {"policies:P10.core_call_prevails", "policies:P10.no_role_labels", "policies:P6.release_gate.surface_requires"} <= stated


def test_the_web_numbers_of_the_dashboards_are_stated_and_read_from_their_modules():
    """The numbers the dashboard rules (WB-16 to WB-20) and the tables' pages state are the web app's own constants, so a change of one fails here."""
    stated = {path: raw for path, raw in CONSTANT.findall(_text()) if path.startswith("web:")}
    assert sorted(stated) == [
        "web:clusterTable.CLUSTER_PAGE_SIZE",
        "web:compoundMarks.FEW_COMPOUNDS",
        "web:genomeBgcPrediction.ATLAS_MAX_CLUSTERS",
        "web:starshipGenes.GENES_PAGE_SIZE",
        "web:stripScale.BREAK_MADS",
        "web:stripScale.LOG_RATIO",
        "web:stripScale.MIN_FOR_BREAK",
    ]
    assert _resolve("web:stripScale.BREAK_MADS") == 10
    assert _resolve("web:stripScale.MIN_FOR_BREAK") == 5
    assert _resolve("web:stripScale.LANE_GAP") == 4.5
    with pytest.raises(KeyError):
        _resolve("web:stripScale.NOT_A_CONSTANT")


@pytest.mark.parametrize(("path", "raw"), sorted(set(CONSTANT.findall(_text()))))
def test_a_constant_the_document_states_is_the_codes(path, raw):
    assert _same(_literal(raw), _resolve(path)), f"docs/features_and_rules.md says `{path} = {raw}`, the code has {_resolve(path)!r}"


def test_a_release_pin_the_document_states_is_the_codes():
    """Each (phrase of the document, the value the code pins): the phrase must be written and must hold the code's value."""
    families = yaml.safe_load((RESOURCES / "virulence" / "virulence_families.yaml").read_text(encoding="utf-8"))["families"]
    kos = yaml.safe_load((RESOURCES / "primary_metabolism_kos.yaml").read_text(encoding="utf-8"))["kos"]
    vocab = yaml.safe_load((REPO_ROOT / "src" / "funsuite_bgc_np" / "annotation_vocab.yaml").read_text(encoding="utf-8"))
    pins = [
        ("ExPASy ENZYME release " + enzyme_db.RELEASE_LABEL, enzyme_db.RELEASE_LABEL),
        ("Gene Ontology release " + go_db.RELEASE, go_db.RELEASE),
        ("NCBI Taxonomy snapshot " + taxdump_db.SNAPSHOT_DATE, taxdump_db.SNAPSHOT_DATE),
        ("TCDB as of " + tcdb_db.SNAPSHOT_DATE, tcdb_db.SNAPSHOT_DATE),
        ("KOfam release " + kofamscan.DATABASE_RELEASE, kofamscan.DATABASE_RELEASE),
        ("Swiss-Prot Fungi " + refhits_db.SWISSPROT_RELEASE, refhits_db.SWISSPROT_RELEASE),
        ("MEROPS " + merops_db.RELEASE, merops_db.RELEASE),
        ("OrthoDB " + evidence_sets.ORTHODB_RELEASE, evidence_sets.ORTHODB_RELEASE),
        (f"{len(families)} curated Pfam, InterPro and MEROPS families", str(len(families))),
        (f"{len(kos):,} orthologs of 49 KEGG maps", f"{len(kos):,}"),
        (f"There are {['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen', 'twenty'][len(vocab['roles'])]}: `scaffold_biosynthesis`", str(len(vocab["roles"]))),
    ]
    text = _text()
    missing = [phrase for phrase, _ in pins if phrase not in text]
    assert missing == [], f"the document does not state: {missing}"
    # Twenty-two annotators run by default (T831 added host_localization), one is opt-in, reconciliation runs last.
    assert len(default_annotator_names()) == 22
    assert "Twenty-two annotators run by default" in text


def test_rule_ids_are_unique_and_every_reference_resolves():
    text = _text()
    defined = re.findall(rf"^\*\*({RULE_ID})[ .]", text, flags=re.MULTILINE)
    assert len(defined) == len(set(defined)), "a rule id is defined twice"
    assert len(defined) >= 100
    referenced = set(re.findall(rf"\b({RULE_ID})\b", text))
    assert sorted(referenced - set(defined)) == [], "a rule id is cited but never defined"


def test_the_document_names_no_task_card_or_board_decision():
    found = []
    for number, line in enumerate(_text().splitlines(), 1):
        found += [f"{number}: {m.group(0)}" for m in FORBIDDEN.finditer(line)]
    assert found == []


def test_the_forbidden_scan_sees_a_task_number():
    for line in ("see T123", "the card says", "a task list", "board decision 56", "decision 42"):
        assert FORBIDDEN.search(line), line
    assert not FORBIDDEN.search("a decision recorded in the report; Tiberius v2.0.9; MIBiG 5.0rc1 (a pre-release)")


def test_no_heading_is_spelled_twice():
    seen: dict[str, int] = {}
    repeated = []
    fenced = False
    for number, line in enumerate(_text().splitlines(), 1):
        if line.startswith("```"):
            fenced = not fenced
        if fenced or not re.match(r"#{1,6} ", line):
            continue
        if line in seen:
            repeated.append(f"{line[:60]} (lines {seen[line]} and {number})")
        seen[line] = number
    assert repeated == []


def test_the_title_and_the_contents_anchors():
    text = _text()
    assert text.splitlines()[0] == "# FunSuite-BGC-NP — Features and Rules"
    anchors = set()
    for line in text.splitlines():
        match = re.match(r"#{1,6} (.+)", line)
        if match:
            slug = re.sub(r"[^\w\- ]", "", match.group(1).lower()).replace(" ", "-")
            anchors.add(slug)
    contents = text[text.index("## Contents"):text.index("### How to read a rule")]
    missing = [a for a in re.findall(r"\]\(#([^)]+)\)", contents) if a not in anchors]
    assert missing == [], f"the contents link to a heading that does not exist: {missing}"


def test_a_pre_release_is_always_called_one():
    """MIBiG 5.0rc1 and eggNOG-mapper 3.0.0-beta6 are pre-releases; the document never states them without saying so on that line or the next."""
    lines = _text().splitlines()
    for number, line in enumerate(lines):
        for name in ("MIBiG 5.0rc1", "eggNOG-mapper 3.0.0-beta6"):
            if name in line and "pre-release" not in line and "5.0rc1 (pre-release)" not in line:
                window = " ".join(lines[number:number + 3])
                assert "pre-release" in window or "a pre-release" in window, f"line {number + 1} names {name} without saying it is a pre-release"
