"""The step guides are named by function, and each old path is a one-line stub naming its new file (T254).

Decision 30 renamed the step docs by function and kept a one-line stub at every old path, so the historical task cards
(which are never edited again) still resolve. These tests pin the table of ``docs/pipeline_five_steps.md`` §3.9, the
stubs, the titles (``# Step N — <title>``, the only place a guide states its number, read from ``pipeline_steps``) and
that nothing reads a stub: every test, module and page opens the new path, and every link of the docs points at it.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from funsuite_bgc_np.pipeline_steps import STEP_IDS, step_badge, step_title

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS = REPO_ROOT / "docs"

#: Old docs path -> new one (``docs/pipeline_five_steps.md`` §3.9).
MOVED = {
    "step_01_bgc_mining.md": "bgc_mining.md",
    "step_02_structure_prediction.md": "chemical_structure.md",
    "step_02_structure_routing.md": "chemical_structure_routing.md",
    "step_02_structure_routing_impact.md": "chemical_structure_routing_impact.md",
    "step_02_structure_routing_mapping.md": "chemical_structure_routing_mapping.md",
    "step_03_chemical_classification.md": "chemical_classification.md",
    "step_04_bioactivity_and_properties.md": "bioactivity_properties.md",
}
#: Each step guide and the step it documents.
GUIDES = {
    "gene_prediction.md": "gene_prediction",
    "bgc_mining.md": "bgc_mining",
    "bgc_annotate.md": "bgc_annotate",
    "chemical_structure.md": "chemical_structure",
    "chemical_structure_routing.md": "chemical_structure",
    "chemical_structure_routing_impact.md": "chemical_structure",
    "chemical_structure_routing_mapping.md": "chemical_structure",
    "chemical_classification.md": "chemical_classification",
    "bioactivity_properties.md": "bioactivity_properties",
}
#: An old docs file name, as a reader would spell it.
OLD_NAME = re.compile(r"step_0[1-4]_(?:" + "|".join(re.escape(old[len("step_0N_"):-3]) for old in MOVED) + r")\*?\.md")
#: Files that may still spell an old name, with the reason. A comment-only edit of a rule env renames the env Snakemake
#: builds for every rule that uses it and forces every host to rerun `funsuite setup`,
#: so these two comments change with the env's next real spec change.
OLD_NAME_ALLOWED = {
    "workflow/envs/npclassifier.yaml",
    "workflow/envs/paras.yaml",
}


def _tracked(*patterns: str) -> list[str]:
    result = subprocess.run(["git", "ls-files", "--", *patterns], cwd=REPO_ROOT, capture_output=True, text=True, check=True, timeout=60)
    # a file deleted from the working tree but not yet committed is still listed by git: it is not there to read
    return [rel for rel in result.stdout.split() if (REPO_ROOT / rel).exists()]


def test_the_table_is_the_specs_rename_table():
    spec = (DOCS / "pipeline_five_steps.md").read_text(encoding="utf-8")
    section = spec[spec.index("### 3.9 Docs"):spec.index("## 4. Legacy policy")]
    rows = dict(re.findall(r"^\| `docs/(step_0[1-4]_\w+\.md)` \| `docs/(\w+\.md)` \|", section, flags=re.MULTILINE))
    assert rows == MOVED


@pytest.mark.parametrize(("old", "new"), sorted(MOVED.items()))
def test_each_old_path_is_a_one_line_stub_naming_its_guide(old, new):
    stub = (DOCS / old).read_text(encoding="utf-8")
    assert len(stub.splitlines()) == 1, f"docs/{old} must stay a one-line stub"
    assert re.findall(r"\]\(([^)\s]+)\)", stub) == [new], f"docs/{old} must link to {new} and nothing else"
    assert f"`docs/{new}`" in stub
    guide = DOCS / new
    assert guide.is_file() and new not in MOVED
    assert len(guide.read_text(encoding="utf-8").splitlines()) > 50, f"docs/{new} is the guide, not another stub"


@pytest.mark.parametrize(("guide", "step"), sorted(GUIDES.items()))
def test_each_guide_states_its_step_number_in_its_title(guide, step):
    title = (DOCS / guide).read_text(encoding="utf-8").splitlines()[0]
    expected = f"# {step_badge(step)} — {step_title(step)}"
    assert title == expected or title.startswith(expected + ":"), (guide, title, expected)


def test_every_step_has_a_guide():
    assert set(GUIDES.values()) == set(STEP_IDS)


def test_nothing_reads_a_stub():
    """No test, module, page, rule or config names an old docs file: a reader opens the guide itself."""
    this_file = Path(__file__).resolve()
    found = []
    for rel in _tracked("src", "tests", "web/src", "workflow", "config", ".tests", "Snakefile"):
        path = REPO_ROOT / rel
        if path.resolve() == this_file or rel in OLD_NAME_ALLOWED or path.suffix in {".gz", ".pkl", ".png", ".h5"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, IsADirectoryError):
            continue
        found += [f"{rel}:{n}: {line.strip()[:120]}" for n, line in enumerate(text.splitlines(), 1) if OLD_NAME.search(line)]
    assert found == []
    for rel in OLD_NAME_ALLOWED:  # an entry that no longer names an old file leaves the list
        assert OLD_NAME.search((REPO_ROOT / rel).read_text(encoding="utf-8")), f"{rel} no longer needs its exception"


def test_no_doc_links_to_a_stub_and_every_docs_link_resolves():
    found = []
    for rel in _tracked("*.md"):
        if rel.startswith("docs/remediation/"):  # the board is history: its links resolve through the stubs
            continue
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)#\s]+\.md)(?:#[^)\s]*)?\)", text):
            if target.startswith(("http://", "https://")):
                continue
            path = (REPO_ROOT / rel).parent / target
            if OLD_NAME.search(target):
                found.append(f"{rel}: links to the stub {target}")
            elif not path.is_file():
                found.append(f"{rel}: links to a missing file {target}")
    assert found == []


def test_the_scans_see_an_old_name():
    for line in (
        'guide = (REPO_ROOT / "docs" / "step_02_structure_prediction.md").read_text()',
        "read('docs', 'step_02_structure_routing.md')",
        "see `docs/step_02_structure_routing*.md`",
        "[guide](docs/step_04_bioactivity_and_properties.md#logs)",
    ):
        assert OLD_NAME.search(line), line
    # a run-log directory of the old layout is not a docs file (T252's scan owns it); spelled in parts so that scan passes
    assert not OLD_NAME.search("/".join(("logs", "run-1", "step_02_structure_prediction", "tool_01.log")))
    assert not OLD_NAME.search("docs/chemical_structure.md")


def _repeated_headings(text: str) -> list[str]:
    """The Markdown headings (outside code fences) that a guide spells twice: a copy of a section that a merge left behind (T667)."""
    seen: dict[str, int] = {}
    repeated: list[str] = []
    fenced = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("```"):
            fenced = not fenced
        if fenced or not re.match(r"#{1,6} ", line):
            continue
        heading = line.strip()
        if heading in seen:
            repeated.append(f"{heading[:70]} (lines {seen[heading]} and {number})")
        seen[heading] = number
    return repeated


@pytest.mark.parametrize("guide", sorted(GUIDES))
def test_a_step_guide_spells_no_heading_twice(guide):
    """T667: ``gene_prediction.md`` held sections 6, 7, 8 and one *As built* twice, the second copies older, until a merge's copy was removed."""
    assert _repeated_headings((DOCS / guide).read_text(encoding="utf-8")) == []


def test_the_repeated_heading_scan_sees_a_copied_section():
    text = "# Guide\n\n## 6. Outputs\n\ntext\n\n## 7. Report\n\n```\n## 6. Outputs\n```\n\n## 6. Outputs\n\nolder\n"
    assert _repeated_headings(text) == ["## 6. Outputs (lines 3 and 13)"]
    assert _repeated_headings(text.replace("## 6. Outputs\n\nolder", "## 6. Outputs (again)\n\nolder")) == []
