"""No sentence BGC Annotate writes for a reader, and no value it writes into a report, names a project task.

A reader of a report, an evidence table, an export or the run log has no task board: ``(card T123)`` and ``(T123's rule)`` mean nothing to them. Policy ids (P1 to P20) and rule ids are
meaningful and stay. What stays beside them is not written for a reader: an exception message, an assertion message and the loader checks of a resource (``_require``), which a developer reads when a
resource is wrong; comments and docstrings.

The scan is structural, so a new sentence cannot slip in under a name: every string literal of ``bgc_annotate/*.py`` that is not a docstring and holds a task number must stand in a ``raise``, an
``assert`` or a ``_require(...)`` call, or be in the short list below with its reason. A literal that is nothing but a task number is caught like a sentence: a value of that kind was once
written into every report's ``metadata.reconciliation.switches``. The sentences of the helpers that reach a BGC Annotate summary (``interproscan``, ``eggnog_fungi``) and of the data file whose
reasons reach a gene's summary (``resources/tcdb/transport_calls.yaml``) are checked by value, and so is the switches block of a report.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import yaml

from funsuite_bgc_np import eggnog_fungi, interproscan
from funsuite_bgc_np.bgc_annotate import reconcile

SRC = Path(__file__).resolve().parents[1] / "src" / "funsuite_bgc_np"
CARD = re.compile(r"\bT\d{2,4}[a-z]?\b")
#: The literals that hold a task number and are neither an exception, an assertion nor a loader check: (file, start of the literal) -> why it stays.
ALLOWED: dict[tuple[str, str], str] = {}
DEVELOPER_CALLS = {"_require"}


def card_literals(source: str, module: str) -> list[tuple[int, str]]:
    """The non-docstring string literals of a module that name a card and are written for a reader (not in a ``raise``, an ``assert`` or a ``_require`` call, not allowed)."""
    tree = ast.parse(source)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                docstrings.add(id(body[0].value))
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings and CARD.search(node.value)):
            continue
        if any(module == name and node.value.startswith(start) for (name, start) in ALLOWED):
            continue
        context, developer = node, False
        while context in parents:
            context = parents[context]
            if isinstance(context, ast.Raise | ast.Assert):
                developer = True
                break
            if isinstance(context, ast.Call) and isinstance(context.func, ast.Name) and context.func.id in DEVELOPER_CALLS:
                developer = True
                break
            if isinstance(context, ast.FunctionDef | ast.Module | ast.ClassDef):
                break
        if not developer:
            found.append((node.lineno, node.value))
    return found


def test_no_annotator_writes_a_card_number_in_a_sentence_a_reader_sees():
    problems = []
    for path in sorted((SRC / "bgc_annotate").glob("*.py")):
        for line, value in card_literals(path.read_text(encoding="utf-8"), path.name):
            problems.append(f"{path.name}:{line}: {value[:140]!r}")
    assert problems == [], "a card number in a written sentence (name the rule, the policy or the decision, never the card):\n" + "\n".join(problems)


def test_the_scan_catches_what_it_is_for_and_lets_a_developer_message_stay():
    sentence = 'summary = {"note": "the rows are left out (T123)"}\n'
    assert card_literals(sentence, "x.py") == [(1, "the rows are left out (T123)")]
    assert card_literals('log(f"seed identity (T487; near 1.0): {x}")\n', "x.py") != []
    assert card_literals('summary = {"note": "a report written before card T479"}\n', "x.py") != []
    assert card_literals('raise ValueError("the table is wrong (T123)")\n', "x.py") == []
    assert card_literals('assert ok, "the table is wrong (T123)"\n', "x.py") == []
    assert card_literals('_require(ok, "the table is wrong (T123)")\n', "x.py") == []
    assert card_literals('SWITCH = {"a": "T123"}\n', "x.py") == [(1, "T123")], "a value that is nothing but a task number is written into a report like any sentence"
    assert card_literals('"""A docstring may name T123."""\nx = 1\n', "x.py") == []
    assert card_literals('x = "a sentence with no card, P1 and BA-11 and decision 79"\n', "x.py") == []


def test_the_helper_sentences_that_reach_a_summary_name_no_card():
    sentences = {
        "interproscan.NOT_OFFERED": list(interproscan.NOT_OFFERED.values()),
        "interproscan.TREEGRAFTER_DEFECT": [interproscan.TREEGRAFTER_DEFECT],
        "interproscan.TREEGRAFTER_PATCH_STATEMENT": [interproscan.TREEGRAFTER_PATCH_STATEMENT],
        "eggnog_fungi.SCOPE_NOTE": [eggnog_fungi.SCOPE_NOTE],
    }
    for name, values in sentences.items():
        for value in values:
            assert CARD.search(value) is None, f"{name} names a card: {value[:140]!r}"


def test_the_reasons_of_the_tcdb_transport_calls_name_no_card():
    """The reason of each entry reaches the summary of a gene whose TCDB row it sets aside, so it is a written sentence; the generator writes it, and the file is what it wrote."""
    data = yaml.safe_load((SRC / "resources" / "tcdb" / "transport_calls.yaml").read_text(encoding="utf-8"))
    reasons = [entry["reason"] for entry in [*data.get("excluded", []), *data.get("included", [])] if isinstance(entry, dict) and "reason" in entry]
    assert len(reasons) >= 10, "the file lists the excluded families with their reasons"
    for reason in reasons:
        assert CARD.search(reason) is None, reason[:140]
    generator = (Path(__file__).resolve().parent / "benchmark" / "tcdb_transport_calls.py").read_text(encoding="utf-8")
    assert "T538's machinery stratum), not solutes" not in generator, "the generator writes the sentence the file holds"


def test_the_switches_a_report_states_are_named_by_their_setting_alone():
    """``metadata.reconciliation.switches`` holds each switch with its value (``tests/test_annotation_reconcile.py`` reads the block of a run), and every switch is a setting reconciliation reads, so it is in the version."""
    assert len(reconcile.SWITCHES) == len(set(reconcile.SWITCHES)) >= 10
    assert set(reconcile.SWITCHES) <= set(reconcile.THRESHOLD_KEYS)
    for name in reconcile.SWITCHES:
        assert CARD.search(name) is None, name
