"""T612 lane (a): the results-tree layout 2, its resolver and the migration of a layout-1 tree (tiny synthetic trees, no tool runs)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from funsuite_bgc_np import step_reports
from funsuite_bgc_np.base import extract_sample_name
from funsuite_bgc_np.pipeline_steps import ANALYSIS_STEPS
from funsuite_bgc_np.results_layout import (
    FOLDERS,
    LEGACY_FOLDERS,
    MANIFEST_NAME,
    ResultsLayout,
    build_manifest,
    migrate_tree,
    plan_migration,
)
from funsuite_bgc_np.server.annotation_rows import AnnotationRowsRefused, tree_file


def _legacy_tree(tmp_path: Path, name: str = "S1") -> Path:
    root = tmp_path / name
    for rel, text in {
        "consolidated/fungi_bgc_consolidated.json": '{"bgcs": []}',
        "consolidated/fungi_bgc_consolidated.gbk": "LOCUS x\n",
        f"consolidated/{name}_consolidated.gbk": "LOCUS x\n",  # the second copy
        "consolidated/corefinder/x.txt": "c",
        "bgc_annotate/bgc_annotate.json": "{}",
        "bgc_annotate/evidence/a.tsv": "h\n",
        "chemical_structure/chemical_structure.json": "{}",
        "merged/fungi_bgc_merged.json": "{}",
        "antismash/region.gbk": "a",
        "logs/pipeline_execution.log": "l",
    }.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_folders_sort_in_pipeline_order():
    names = list(FOLDERS.values())
    assert names == sorted(names)
    assert FOLDERS["input"].startswith("a_") and FOLDERS["final"].startswith("h_") and FOLDERS["logs"].startswith("i_") and FOLDERS["work"].startswith("z_")
    for step in ANALYSIS_STEPS:  # the number in the folder name is the step's own (pipeline_steps stays the one place)
        assert f"_step{step.number}_" in FOLDERS[step.id], step.id
    assert "_step0_" in FOLDERS["gene_prediction"]


def test_a_layout1_tree_resolves_unchanged(tmp_path):
    root = _legacy_tree(tmp_path)
    layout = ResultsLayout(root)
    assert layout.version == 1
    assert layout.locate(step_reports.BGC_MINING_REPORT) == root / "consolidated" / "fungi_bgc_consolidated.json"
    assert layout.tool_dir("bgc_mining", "antismash") == root / "antismash"


def test_migration_moves_everything_once_and_deletes_nothing(tmp_path):
    root = _legacy_tree(tmp_path)
    before = sorted(p.read_text() for p in root.rglob("*") if p.is_file())
    plan = plan_migration(root)
    assert any(m.reason == "duplicate" and m.source.endswith("S1_consolidated.gbk") for m in plan)
    manifest = migrate_tree(root)
    layout = ResultsLayout(root)
    assert layout.version == 2 and manifest["layout_version"] == 2
    assert (root / "c_step1_bgc_mining" / "bgc_mining.json").is_file()
    assert (root / "c_step1_bgc_mining" / "tools" / "antismash" / "region.gbk").is_file()
    assert (root / "c_step1_bgc_mining" / "tools" / "corefinder" / "x.txt").is_file() is False  # corefinder is inside consolidated/
    assert (root / "c_step1_bgc_mining" / "corefinder" / "x.txt").is_file()
    assert (root / "h_final_output" / "fungi_bgc_merged.json").is_file()
    assert (root / "trash_to_review" / "S1_consolidated.gbk").is_file()
    after = sorted(p.read_text() for p in root.rglob("*") if p.is_file() and p.name not in (MANIFEST_NAME, "README.txt"))
    assert after == before  # every byte is still there
    assert not (root / "consolidated").exists() and not (root / "antismash").exists()
    # the logical names (step_reports constants) now find the moved files
    assert layout.locate(step_reports.BGC_MINING_REPORT).name == "bgc_mining.json"
    assert layout.locate(step_reports.BGC_ANNOTATE_REPORT) == root / "d_step2_bgc_annotate" / "bgc_annotate.json"
    assert layout.legacy_of("c_step1_bgc_mining/bgc_mining.json") == Path("consolidated/fungi_bgc_consolidated.json")
    assert plan_migration(root) == []
    assert json.loads((root / MANIFEST_NAME).read_text())["legacy_map"]["c_step1_bgc_mining/bgc_mining.json"] == "consolidated/fungi_bgc_consolidated.json"


def test_the_readers_find_a_migrated_tree(tmp_path):
    root = _legacy_tree(tmp_path)
    migrate_tree(root)
    report = step_reports.first_report(root, [step_reports.BGC_ANNOTATE_REPORT], next_command="x")
    assert report == root / "d_step2_bgc_annotate" / "bgc_annotate.json"
    assert step_reports.sample_dir_of_report(report) == root
    assert tree_file(root, step_reports.BGC_ANNOTATE_REPORT, "report") == report
    assert extract_sample_name(root / "c_step1_bgc_mining" / "tools" / "antismash") == "S1"
    assert extract_sample_name(root / "c_step1_bgc_mining") == "S1"
    with pytest.raises(AnnotationRowsRefused):
        tree_file(root, Path("bioactivity_properties/bioactivity_properties.json"), "report")


def test_a_pre_five_step_tree_is_still_refused_under_layout_2(tmp_path):
    root = tmp_path / "S2"
    old = root / next(iter(step_reports.PRE_FIVE_STEP_REPORTS.values()))[0]
    old.parent.mkdir(parents=True)
    old.write_text("{}")
    assert step_reports.pre_five_step_problem(root)


def test_the_manifest_lists_every_file_with_its_hash(tmp_path):
    root = _legacy_tree(tmp_path)
    manifest = build_manifest(root)
    assert manifest["layout_version"] == 1
    paths = {f["path"]: f for f in manifest["files"]}
    assert "consolidated/fungi_bgc_consolidated.json" in paths and len(paths["consolidated/fungi_bgc_consolidated.json"]["sha256"]) == 64


def test_migration_refuses_an_existing_target(tmp_path):
    root = _legacy_tree(tmp_path)
    (root / "c_step1_bgc_mining").mkdir()
    assert ResultsLayout(root).version == 2
    assert plan_migration(root) == []  # already layout 2 (mixed trees are read, not moved)


def test_writers_follow_the_layout_of_the_tree(tmp_path):
    """T620: a layout-1 tree is written in layout 1, a migrated one in layout 2 (no layout-1 folder appears beside it)."""
    from funsuite_bgc_np.results_layout import write_path

    legacy = _legacy_tree(tmp_path, "L1")
    assert write_path(legacy, step_reports.CHEMICAL_CLASSIFICATION_DIR) == legacy / "chemical_classification"
    assert write_path(legacy, step_reports.MERGED_DATASET_REPORT) == legacy / "merged" / "fungi_bgc_merged.json"
    migrated = _legacy_tree(tmp_path, "L2")
    migrate_tree(migrated)
    assert write_path(migrated, step_reports.CHEMICAL_CLASSIFICATION_DIR) == migrated / FOLDERS["chemical_classification"]
    assert write_path(migrated, step_reports.CHEMICAL_CLASSIFICATION_REPORT) == migrated / FOLDERS["chemical_classification"] / "chemical_classification.json"
    assert write_path(migrated, step_reports.MERGED_DATASET_REPORT) == migrated / FOLDERS["final"] / "fungi_bgc_merged.json"
    assert write_path(migrated, step_reports.BGC_MINING_REPORT) == migrated / FOLDERS["bgc_mining"] / "bgc_mining.json"


def test_no_two_files_of_the_tree_hold_the_same_bytes(tmp_path):
    """T620 b4: one copy of each file; zero-byte files, header-only tables and z_work are exempt."""
    from funsuite_bgc_np.results_layout import find_duplicates

    root = tmp_path / "S"
    for rel, text in {
        "c_step1_bgc_mining/bgc_mining.gbk": "LOCUS x\n",
        "h_final_output/copy.gbk": "LOCUS x\n",  # a duplicate
        "c_step1_bgc_mining/a.tsv": "col\n",
        "d_step2_bgc_annotate/b.tsv": "col\n",  # header-only: exempt
        "c_step1_bgc_mining/empty1": "",
        "d_step2_bgc_annotate/empty2": "",  # zero bytes: exempt
        "z_work/c_step1_bgc_mining/stage.gbk": "LOCUS x\n",  # working data: not looked at
    }.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert find_duplicates(root) == [["c_step1_bgc_mining/bgc_mining.gbk", "h_final_output/copy.gbk"]]
    (root / "h_final_output" / "copy.gbk").unlink()
    assert find_duplicates(root) == []


class TestWorkDir:
    """T621: ``z_work/`` holds the working data a step left; it is kept, emptied on request, never zipped, never a duplicate and never what makes a tree layout 2."""

    def test_a_tool_folder_belongs_to_its_sample_in_both_layouts(self, tmp_path):
        from funsuite_bgc_np.results_layout import sample_root_of

        assert sample_root_of(tmp_path / "S" / "fbgm") == tmp_path / "S"
        assert sample_root_of(tmp_path / "S" / "c_step1_bgc_mining" / "tools" / "fbgm") == tmp_path / "S"

    def test_stash_moves_replaces_and_clean_work_empties(self, tmp_path):
        from funsuite_bgc_np.results_layout import clean_work, stash_in_work, work_dir

        root = tmp_path / "S"
        (root / "fbgm" / "seq").mkdir(parents=True)
        (root / "fbgm" / "seq" / "contig.fasta").write_text(">a\nAC\n")
        kept = stash_in_work(root, "c_step1_bgc_mining", "fbgm", root / "fbgm" / "seq")
        assert kept == work_dir(root, "c_step1_bgc_mining", "fbgm") / "seq" and (kept / "contig.fasta").is_file()
        assert not (root / "fbgm" / "seq").exists()
        assert stash_in_work(root, "c_step1_bgc_mining", "fbgm", root / "fbgm" / "seq") is None  # nothing to move
        assert ResultsLayout(root).version == 1  # z_work does not make a layout-2 tree
        assert clean_work(root) == 1 and not (root / "z_work").exists() and clean_work(root) == 0

    def test_z_work_is_not_zipped_and_not_a_duplicate(self, tmp_path):
        import zipfile

        from funsuite_bgc_np.results_layout import find_duplicates
        from funsuite_bgc_np.server.app import zip_results_tree

        root = tmp_path / "S"
        (root / "z_work" / "x").mkdir(parents=True)
        (root / "z_work" / "x" / "w.txt").write_text("same")
        (root / "c_step1_bgc_mining").mkdir()
        (root / "c_step1_bgc_mining" / "r.txt").write_text("same")
        with zipfile.ZipFile(tmp_path / "z.zip", "w") as zf:
            zip_results_tree(zf, root, "S")
        with zipfile.ZipFile(tmp_path / "z.zip") as zf:
            assert zf.namelist() == ["S/c_step1_bgc_mining/r.txt"]
        assert find_duplicates(root) == []


def test_the_maintainer_scripts_of_the_benchmark_read_a_tree_through_the_layout():
    """A maintainer script that joins a layout-1 folder name onto a tree (``tree / "bgc_annotate/..."``) finds nothing in a tree the
    pipeline writes today (layout 2, ``d_step2_bgc_annotate/``): every one reads the tree through ``ResultsLayout`` (``locate``,
    ``step_folder``) instead. Only a path join is a fault here: a docstring, an ``--help`` text and a list of both spellings (the campaign
    runner keeps the files it copies back under either) name the old folder on purpose.
    """
    import ast

    legacy = tuple(name.rstrip("/") for name in LEGACY_FOLDERS.values())
    guilty: dict[str, list[tuple[int, str]]] = {}
    for script in sorted((Path(__file__).resolve().parent / "benchmark").glob("*.py")):
        joined = [
            (node.lineno, node.right.value)
            for node in ast.walk(ast.parse(script.read_text(encoding="utf-8")))
            if isinstance(node, ast.BinOp)
            and isinstance(node.op, ast.Div)
            and isinstance(node.right, ast.Constant)
            and isinstance(node.right.value, str)
            and node.right.value.split("/")[0] in legacy
        ]
        if joined:
            guilty[script.name] = joined
    assert guilty == {}, (
        f"a layout-1 folder joined onto a tree: {guilty}; read it with funsuite_bgc_np.results_layout.locate(tree, step_reports.<CONSTANT>) "
        "or ResultsLayout(tree).step_folder(<step>)"
    )
