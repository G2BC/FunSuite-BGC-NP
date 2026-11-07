"""A fresh run writes layout 2 (T623): the tool folders, the consolidation's files and the logs, and a layout-1 tree stays layout 1.

Every test here is marked ``layout2`` (``tests/conftest.py``): the layout of a tree left empty is 2, whatever the production constant says.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np.base import tool_output_path
from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.mining import run_antismash
from funsuite_bgc_np.reporting import resolve_log_root
from funsuite_bgc_np.results_layout import FOLDERS, MANIFEST_NAME, ResultsLayout, migrate_tree, refresh_manifest, sample_root_of, verify_manifest, write_input_record
import test_consolidation

pytestmark = pytest.mark.layout2


def test_the_layout_of_a_tree_is_decided_by_what_it_holds(tmp_path: Path) -> None:
    assert ResultsLayout(tmp_path / "absent").version == 2
    (tmp_path / "empty").mkdir()
    assert ResultsLayout(tmp_path / "empty").version == 2
    for name in ("antismash", "consolidated", "logs"):
        (tmp_path / f"legacy-{name}" / name).mkdir(parents=True)
        assert ResultsLayout(tmp_path / f"legacy-{name}").version == 1, name
    (tmp_path / "marked").mkdir()
    (tmp_path / "marked" / MANIFEST_NAME).write_text(json.dumps({"layout_version": 2}), encoding="utf-8")
    assert ResultsLayout(tmp_path / "marked").version == 2


def test_a_layout_1_tree_is_still_written_in_layout_1(tmp_path: Path) -> None:
    (tmp_path / "bgc_annotate").mkdir()
    layout = ResultsLayout(tmp_path)
    assert layout.write_path("antismash") == tmp_path / "antismash"
    assert layout.write_path("consolidated/fungi_bgc_consolidated.json") == tmp_path / "consolidated" / "fungi_bgc_consolidated.json"


def test_a_mining_tool_folder_of_a_fresh_sample_is_in_the_tools_folder(tmp_path: Path) -> None:
    sample = tmp_path / "results" / "S1"
    expected = sample / FOLDERS["bgc_mining"] / "tools" / "antismash"
    assert tool_output_path(tmp_path / "genome", tmp_path / "results", "antismash", sample_name="S1") == expected
    assert tool_output_path(tmp_path / "genome", sample, "antismash", sample_name="S1") == expected
    assert tool_output_path(tmp_path / "genome", expected, "antismash", sample_name="S1") == expected
    assert sample_root_of(expected) == sample
    # a tool that is no BGC Mining tool keeps its place beside the step folders
    assert tool_output_path(tmp_path / "genome", sample, "smips", sample_name="S1") == sample / "smips"


def test_run_antismash_writes_its_folder_in_layout_2(tmp_path: Path) -> None:
    for name in ("genome.fna", "genes.gff3"):
        (tmp_path / name).touch()
    with patch("funsuite_bgc_np.mining.shutil.which", return_value="antismash"), patch("funsuite_bgc_np.mining.run_process"):
        result = run_antismash(tmp_path, output_dir=tmp_path / "results", cpus=4)
    assert result == tmp_path / "results" / tmp_path.name / FOLDERS["bgc_mining"] / "tools" / "antismash"


def test_the_logs_of_a_fresh_sample_go_to_i_logs(tmp_path: Path) -> None:
    assert resolve_log_root(beside=tmp_path / "S1") == tmp_path / "S1" / FOLDERS["logs"]


def test_the_consolidation_reads_and_writes_a_layout_2_tree(tmp_path: Path) -> None:
    helper = test_consolidation.TestStarfishCaptainReport()
    legacy = helper._sample_dir(tmp_path / "legacy")
    base = consolidate_sample(sample_dir=legacy, run_mibig_blast=False, run_bigscape=False)
    tree = tmp_path / "tree" / legacy.name
    shutil.copytree(legacy, tree, ignore=shutil.ignore_patterns("consolidated"))
    migrate_tree(tree)
    assert (tree / FOLDERS["bgc_mining"] / "tools" / "starfish").is_dir() and not (tree / "starfish").exists()

    report = consolidate_sample(sample_dir=tree, run_mibig_blast=False, run_bigscape=False)

    assert sorted(report.tools_detected) == sorted(base.tools_detected)
    assert [b.model_dump(mode="json")["consolidated_id"] for b in report.bgcs] == [b.model_dump(mode="json")["consolidated_id"] for b in base.bgcs]
    written = sorted(p.name for p in (tree / FOLDERS["bgc_mining"]).glob("bgc_mining.*"))
    assert {"bgc_mining.json", "bgc_mining.tsv", "bgc_mining.gff3"} <= set(written)
    assert not (tree / "consolidated").exists(), "no layout-1 folder beside layout 2"


def test_funsuite_consolidate_ends_bgc_mining_with_the_manifest_in_layout_2_only(tmp_path: Path) -> None:
    """T627: the Snakemake rule runs ``funsuite consolidate``; the CLI and the web job write the manifest at the end of BGC Mining, so does it."""
    from funsuite_bgc_np.cli import main

    helper = test_consolidation.TestStarfishCaptainReport()
    legacy = helper._sample_dir(tmp_path / "legacy")
    tree = tmp_path / "tree" / legacy.name
    shutil.copytree(legacy, tree, ignore=shutil.ignore_patterns("consolidated"))
    migrate_tree(tree)
    (tree / MANIFEST_NAME).unlink()
    assert main(["consolidate", str(tree), "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs")]) in (0, None)
    manifest = json.loads((tree / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert manifest["layout_version"] == 2 and any(f["path"] == f"{FOLDERS['bgc_mining']}/bgc_mining.json" for f in manifest["files"])
    assert verify_manifest(tree)["missing"] == []
    # a layout-1 tree is not turned into layout 2 by it
    other = helper._sample_dir(tmp_path / "other")
    assert main(["consolidate", str(other), "--skip-bigscape", "--skip-mibig-blast", "--log-dir", str(tmp_path / "logs2")]) in (0, None)
    assert not (other / MANIFEST_NAME).exists()


def test_a_migration_lists_antismashs_own_zip_in_trash_to_review_and_keeps_any_other_zip(tmp_path: Path) -> None:
    """T627: antiSMASH 8.0.4 repackaged its folder as ``<stem>.zip`` (new runs pass ``--no-zip-output``); an older tree's copy is listed, never deleted."""
    import zipfile

    tree = tmp_path / "S1"
    folder = tree / "antismash"
    (folder / "js").mkdir(parents=True)
    (folder / "S1.json").write_text('{"records": []}', encoding="utf-8")
    (folder / "js" / "regions.js").write_text("var a = 1;", encoding="utf-8")
    with zipfile.ZipFile(folder / "S1.zip", "w") as archive:
        archive.writestr("js/", "")
        archive.write(folder / "S1.json", "S1.json")
        archive.write(folder / "js" / "regions.js", "js/regions.js")
    with zipfile.ZipFile(folder / "mine.zip", "w") as archive:  # the user's own archive: a member the folder does not hold
        archive.writestr("notes.txt", "keep me")
    (folder / "broken.zip").write_bytes(b"not a zip")

    manifest = migrate_tree(tree)

    tools = tree / FOLDERS["bgc_mining"] / "tools" / "antismash"
    assert (tree / "trash_to_review" / "antismash" / "S1.zip").is_file() and not (tools / "S1.zip").exists()
    assert (tools / "mine.zip").is_file() and (tools / "broken.zip").is_file() and (tools / "S1.json").is_file()
    assert "antismash/S1.zip -> trash_to_review/antismash/S1.zip" in (tree / "trash_to_review" / "README.txt").read_text(encoding="utf-8")
    assert verify_manifest(tree)["missing"] == [] and manifest["layout_version"] == 2


def test_the_input_record_and_the_manifest_are_written_for_layout_2_only(tmp_path: Path) -> None:
    genome = tmp_path / "g.gbk"
    genome.write_text("LOCUS x\n", encoding="utf-8")
    fresh = tmp_path / "fresh"
    record = write_input_record(fresh, [genome], entry="bgc_mining")
    assert record == fresh / FOLDERS["input"] / "input_record.json"
    data = json.loads(record.read_text(encoding="utf-8"))
    assert data["files"][0]["name"] == "g.gbk" and len(data["files"][0]["sha256"]) == 64 and data["entry"] == "bgc_mining"
    assert refresh_manifest(fresh) == fresh / MANIFEST_NAME
    manifest = json.loads((fresh / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert manifest["layout_version"] == 2 and manifest["hashed"] is True
    assert any(f["path"] == f"{FOLDERS['input']}/input_record.json" for f in manifest["files"])

    # T624: everything outside z_work/ and trash_to_review/ is hashed and verified; those two are listed by size
    (fresh / FOLDERS["work"] / "d_step2_bgc_annotate").mkdir(parents=True)
    (fresh / FOLDERS["work"] / "d_step2_bgc_annotate" / "cache.bin").write_bytes(b"cache")
    (fresh / "trash_to_review").mkdir()
    (fresh / "trash_to_review" / "second.gbk").write_text("copy")
    refresh_manifest(fresh)
    by_path = {f["path"]: f for f in json.loads((fresh / MANIFEST_NAME).read_text(encoding="utf-8"))["files"]}
    assert len(by_path[f"{FOLDERS['input']}/input_record.json"]["sha256"]) == 64
    assert "sha256" not in by_path[f"{FOLDERS['work']}/d_step2_bgc_annotate/cache.bin"] and "sha256" not in by_path["trash_to_review/second.gbk"]
    assert verify_manifest(fresh) == {"missing": [], "changed": [], "added": []}
    (fresh / FOLDERS["work"] / "d_step2_bgc_annotate" / "cache.bin").write_bytes(b"another size")  # working data: not compared by content
    record.write_text(record.read_text(encoding="utf-8").replace("g.gbk", "h.gbk"), encoding="utf-8")  # same size, other content
    (fresh / FOLDERS["final"]).mkdir()
    (fresh / FOLDERS["final"] / "new.tsv").write_text("x\n")
    assert verify_manifest(fresh) == {"missing": [], "changed": [f"{FOLDERS['input']}/input_record.json"], "added": [f"{FOLDERS['final']}/new.tsv"]}
    record.unlink()
    assert verify_manifest(fresh)["missing"] == [f"{FOLDERS['input']}/input_record.json"]
    with pytest.raises(FileNotFoundError):
        verify_manifest(tmp_path / "nowhere")

    legacy = tmp_path / "legacy"
    (legacy / "consolidated").mkdir(parents=True)
    assert write_input_record(legacy, [genome], entry="bgc_mining") is None
    assert refresh_manifest(legacy) is None
    assert not (legacy / MANIFEST_NAME).exists() and not (legacy / FOLDERS["input"]).exists(), "a manifest never turns a layout-1 tree into layout 2"


def test_bgc_annotate_keeps_its_caches_and_raw_files_in_z_work_in_layout_2(tmp_path: Path) -> None:
    from funsuite_bgc_np.bgc_annotate.runner import working_base

    sample = tmp_path / "S1"
    step = sample / FOLDERS["bgc_annotate"]
    assert working_base(step) == sample / FOLDERS["work"] / FOLDERS["bgc_annotate"]
    legacy = tmp_path / "S2"
    (legacy / "consolidated").mkdir(parents=True)
    assert working_base(legacy / "bgc_annotate") == legacy / "bgc_annotate", "a layout-1 tree keeps `cache/` and `raw/` in the step directory"
    assert working_base(tmp_path / "somewhere" / "else") == tmp_path / "somewhere" / "else"


def test_a_migration_moves_the_working_data_to_z_work_and_leaves_no_duplicate(tmp_path: Path) -> None:
    from funsuite_bgc_np.fbgm import FBGM_WORKING_NAMES
    from funsuite_bgc_np.results_layout import BGC_ANNOTATE_WORK_NAMES, FBGM_WORKING_NAMES as LAYOUT_FBGM_NAMES, find_duplicates

    assert LAYOUT_FBGM_NAMES == FBGM_WORKING_NAMES
    tree = tmp_path / "S1"
    (tree / "bgc_annotate" / "cache" / "x").mkdir(parents=True)
    (tree / "bgc_annotate" / "cache" / "x" / "chunk.json").write_text("{}", encoding="utf-8")
    (tree / "bgc_annotate" / "raw" / "x").mkdir(parents=True)
    (tree / "bgc_annotate" / "raw" / "x" / "out.tsv").write_text("a\\nb\\n", encoding="utf-8")
    (tree / "bgc_annotate" / "interproscan").mkdir()
    (tree / "bgc_annotate" / "interproscan" / "out.tsv").write_text("a\\nb\\n", encoding="utf-8")
    (tree / "bgc_annotate" / "bgc_annotate.json").write_text("{}", encoding="utf-8")
    (tree / "fbgm" / "seq" / "1").mkdir(parents=True)
    (tree / "fbgm" / "seq" / "1" / "contig.fasta").write_text(">c\\nACGT\\n", encoding="utf-8")
    (tree / "fbgm" / "putative_BGC.csv").write_text("a\\n", encoding="utf-8")
    migrate_tree(tree)
    assert BGC_ANNOTATE_WORK_NAMES == ("cache", "raw")
    work = tree / FOLDERS["work"]
    assert (work / FOLDERS["bgc_annotate"] / "cache" / "x" / "chunk.json").is_file() and (work / FOLDERS["bgc_annotate"] / "raw" / "x" / "out.tsv").is_file()
    assert (work / FOLDERS["bgc_mining"] / "fbgm" / "seq" / "1" / "contig.fasta").is_file()
    assert (tree / FOLDERS["bgc_mining"] / "tools" / "fbgm" / "putative_BGC.csv").is_file()
    assert (tree / FOLDERS["bgc_annotate"] / "bgc_annotate.json").is_file() and not (tree / "bgc_annotate").exists() and not (tree / "fbgm").exists()
    assert find_duplicates(tree) == []


def test_a_web_job_reads_the_layout_2_tree_bgc_mining_wrote(tmp_path, monkeypatch) -> None:
    """The web job asks the tree for BGC Mining's report and the CoreFinder run, so a layout-2 tree (`c_step1_bgc_mining/bgc_mining.json`) is read, not a layout-1 path."""
    from funsuite_bgc_np.server import pipeline_runner
    from funsuite_bgc_np.server.job_manager import JobManager

    monkeypatch.chdir(tmp_path)
    out_root = tmp_path / "results"
    step = out_root / "S1" / FOLDERS["bgc_mining"]
    own = step / "corefinder"

    def fake_discover(genomes, **kwargs):
        own.mkdir(parents=True)
        (own / "S1_corefinder_summary.tsv").write_text("sample\\n", encoding="utf-8")
        metadata = {"corefinder": {"status": "completed", "reused": False, "reused_from": None, "output_dir": str(own), "bgcs_enriched": 2}}
        (step / "bgc_mining.json").write_text(json.dumps({"metadata": metadata}), encoding="utf-8")

    def preflight(jm, jid, rep, step_id, tools, **kwargs):
        if step_id == "chemical_structure":
            raise RuntimeError("stopped before Chemical Structure")

    monkeypatch.setattr(pipeline_runner, "discover_bgcs", fake_discover)
    monkeypatch.setattr(pipeline_runner, "_preflight", preflight)
    jm = JobManager()
    jm.create_job("j-l2", "S1", str(tmp_path), str(out_root))
    pipeline_runner.run_pipeline_worker("j-l2", "S1", tmp_path, out_root, skip_corefinder=False, skip_bigscape=True, skip_mibig_blast=True, paras=False, job_manager=jm)
    job = jm.get_job("j-l2")
    assert job.status == "failed" and "stopped before Chemical Structure" in job.error_message, job.error_message
    assert job.tools["corefinder"].output_artifact == str(own / "S1_corefinder_summary.tsv")
    assert not (out_root / "S1" / "consolidated").exists() and not (out_root / "S1" / "logs").exists(), "no layout-1 folder beside layout 2"
    assert any((out_root / "S1" / FOLDERS["logs"]).glob("run-*")), "the run logs of a fresh job are in i_logs/"


def test_the_workflow_paths_follow_the_fresh_layout_and_a_layout_1_sample_is_refused(tmp_path: Path) -> None:
    from funsuite_bgc_np.results_layout import layout1_samples, snakemake_path

    assert snakemake_path("results/{sample}/consolidated/fungi_bgc_consolidated.json") == "results/{sample}/c_step1_bgc_mining/bgc_mining.json"
    assert snakemake_path("results/s/antismash") == "results/s/c_step1_bgc_mining/tools/antismash"
    assert snakemake_path("results/s/merged/fungi_bgc_merged.json") == "results/s/h_final_output/fungi_bgc_merged.json"
    assert snakemake_path("results/s/gene_prediction") == "results/s/b_step0_gene_prediction"
    assert snakemake_path("results/s") == "results/s" and snakemake_path("logs/s/x.log") == "logs/s/x.log"
    (tmp_path / "old" / "consolidated").mkdir(parents=True)
    (tmp_path / "new" / FOLDERS["bgc_mining"]).mkdir(parents=True)
    (tmp_path / "empty").mkdir()
    assert layout1_samples(tmp_path, ["old", "new", "empty", "absent"]) == ["old"]


def test_bigscapes_database_and_full_network_are_working_data_in_layout_2(tmp_path: Path) -> None:
    """T624: a finished run's database and ``*_full.network`` go to z_work/; the run is still seen as finished there, and a migration moves the same files."""
    from funsuite_bgc_np.bigscape import (
        bigscape_run_completed,
        find_bigscape_db,
        restore_bigscape_database,
        stash_bigscape_working_files,
    )
    from funsuite_bgc_np.results_layout import BGC_MINING_WORK_STEP, FOLDERS as LAYOUT_FOLDERS

    import sqlite3

    assert BGC_MINING_WORK_STEP == LAYOUT_FOLDERS["bgc_mining"]

    def make_run(output: Path) -> None:
        (output / "output_files" / "funsuite_2026_c0.3" / "NRPS").mkdir(parents=True)
        (output / "output_files" / "funsuite_2026_c0.3" / "NRPS" / "NRPS_c0.30.network").write_text("a\tb\t0.1\n", encoding="utf-8")
        (output / "output_files" / "funsuite_2026_full.network").write_text("a\tb\t0.1\n", encoding="utf-8")
        connection = sqlite3.connect(output / f"{output.name}.db")
        connection.execute("CREATE TABLE run (id INTEGER, label TEXT, end_time TEXT)")
        connection.execute("INSERT INTO run VALUES (1, 'funsuite_2026', '2026-10-31')")
        connection.commit()
        connection.close()

    tree = tmp_path / "S"
    output = tree / FOLDERS["bgc_mining"] / "bigscape"
    make_run(output)
    moved = stash_bigscape_working_files(output)
    work = tree / FOLDERS["work"] / FOLDERS["bgc_mining"] / "bigscape"
    assert sorted(p.name for p in moved) == ["bigscape.db", "funsuite_2026_full.network"] and (work / "bigscape.db").is_file()
    assert (output / "output_files" / "funsuite_2026_c0.3" / "NRPS" / "NRPS_c0.30.network").is_file(), "the per-bin network FunSuite reads stays"
    assert find_bigscape_db(output) == work / "bigscape.db" and bigscape_run_completed(output, "funsuite_2026")
    restore_bigscape_database(output)  # BiG-SCAPE runs again in the folder: one shared database
    assert (output / "bigscape.db").is_file() and not (work / "bigscape.db").exists() and find_bigscape_db(output) == output / "bigscape.db"

    other = tmp_path / "elsewhere" / "bigscape"  # not in a layout-2 tree: nothing moves
    make_run(other)
    assert stash_bigscape_working_files(other) == [] and (other / "bigscape.db").is_file()

    # a layout-1 tree migrated: the same files go to z_work/, the rest of consolidated/bigscape/ is the folder's move
    legacy = tmp_path / "L"
    make_run(legacy / "consolidated" / "bigscape")
    (legacy / "consolidated" / "fungi_bgc_consolidated.json").write_text("{}", encoding="utf-8")
    make_run(legacy / "bigscape")
    manifest = migrate_tree(legacy)
    target = legacy / FOLDERS["work"] / FOLDERS["bgc_mining"] / "bigscape"
    assert (target / "bigscape.db").is_file() and (target / "funsuite_2026_full.network").is_file()
    assert (legacy / FOLDERS["bgc_mining"] / "bigscape" / "output_files" / "funsuite_2026_c0.3" / "NRPS" / "NRPS_c0.30.network").is_file()
    assert not (legacy / "consolidated").exists() and not (legacy / "bigscape").exists()
    assert not any(p.name.endswith("_full.network") or p.suffix == ".db" for p in (legacy / FOLDERS["bgc_mining"]).rglob("*") if p.is_file())
    assert any(path.startswith(FOLDERS["work"] + "/") for path in manifest["legacy_map"])


def test_funbgcexs_second_cluster_folder_is_working_data_in_layout_2_only(tmp_path: Path) -> None:
    from funsuite_bgc_np.results_layout import FUNBGCEX_WORKING_NAMES, stash_tool_working_data

    assert FUNBGCEX_WORKING_NAMES == ("all_clusters",)
    layout2 = tmp_path / "S"
    tool = layout2 / FOLDERS["bgc_mining"] / "tools" / "funbgcex"
    for base in (tool / "all_clusters" / "G_BGCs", tool / "results" / "S_results" / "BGCs"):
        base.mkdir(parents=True)
        (base / "BGC1.gbk").write_text("LOCUS x\n", encoding="utf-8")
    assert stash_tool_working_data(tool, "funbgcex", FUNBGCEX_WORKING_NAMES) == {"all_clusters": f"{FOLDERS['work']}/{FOLDERS['bgc_mining']}/funbgcex/all_clusters"}
    assert not (tool / "all_clusters").exists() and (tool / "results" / "S_results" / "BGCs" / "BGC1.gbk").is_file()
    from funsuite_bgc_np.results_layout import find_duplicates

    assert find_duplicates(layout2) == []

    legacy = tmp_path / "L"
    (legacy / "funbgcex" / "all_clusters").mkdir(parents=True)
    (legacy / "consolidated").mkdir()
    assert stash_tool_working_data(legacy / "funbgcex", "funbgcex", FUNBGCEX_WORKING_NAMES) == {}
    assert (legacy / "funbgcex" / "all_clusters").is_dir() and not (legacy / FOLDERS["work"]).exists()
    migrate_tree(legacy)
    assert (legacy / FOLDERS["work"] / FOLDERS["bgc_mining"] / "funbgcex" / "all_clusters").is_dir()
    assert not (legacy / FOLDERS["bgc_mining"] / "tools" / "funbgcex" / "all_clusters").exists()


def test_tool_copies_of_funbgcex_and_starfish_are_working_data_in_layout_2_only(tmp_path: Path) -> None:
    """T626: FunBGCeX's per-genome ``BGCs.csv`` (a copy of ``allBGCs.csv``) and starfish's ``geneFinder/metaeukData`` (copies of ``<ome>_tyr.fas/.gff``) move to
    ``z_work/``; a file that differs, or an upstream report's own pair, stays; a layout-1 tree keeps all of it; a migration moves them too."""
    from funsuite_bgc_np.results_layout import find_duplicates, stash_tool_copies, tool_copy_paths

    def build(tool_root: Path, *, same_csv: bool = True, same_meta: bool = True) -> None:
        funbgcex = tool_root / "funbgcex"
        (funbgcex / "results" / "S_results").mkdir(parents=True)
        (funbgcex / "allBGCs.csv").write_text("BGC no.,Scaffold\n1,S\n", encoding="utf-8")
        (funbgcex / "results" / "S_results" / "BGCs.csv").write_text("BGC no.,Scaffold\n1,S\n" if same_csv else "BGC no.,Scaffold\n2,S\n", encoding="utf-8")
        finder = tool_root / "starfish" / "geneFinder"
        (finder / "metaeukData").mkdir(parents=True)
        (finder / "S_tyr.fas").write_text(">a\nMK\n", encoding="utf-8")
        (finder / "metaeukData" / "S.headersMap.tsv").write_text("a\tb\n", encoding="utf-8")  # MetaEuk's own scratch file: goes with the folder
        (finder / "metaeukData" / "S.fas").write_text(">a\nMK\n" if same_meta else ">a\nMR\n", encoding="utf-8")

    layout2 = tmp_path / "S"
    build(layout2 / FOLDERS["bgc_mining"] / "tools")
    assert find_duplicates(layout2)  # both pairs are seen before the move
    funbgcex, starfish = layout2 / FOLDERS["bgc_mining"] / "tools" / "funbgcex", layout2 / FOLDERS["bgc_mining"] / "tools" / "starfish"
    work = f"{FOLDERS['work']}/{FOLDERS['bgc_mining']}"
    assert stash_tool_copies(funbgcex, "funbgcex") == {"results/S_results/BGCs.csv": f"{work}/funbgcex/BGCs.csv"}
    assert stash_tool_copies(starfish, "starfish") == {"geneFinder/metaeukData": f"{work}/starfish/metaeukData"}
    assert (funbgcex / "allBGCs.csv").is_file() and (starfish / "geneFinder" / "S_tyr.fas").is_file()
    assert find_duplicates(layout2) == []

    different = tmp_path / "D"
    build(different / FOLDERS["bgc_mining"] / "tools", same_csv=False, same_meta=False)
    assert tool_copy_paths("funbgcex", different / FOLDERS["bgc_mining"] / "tools" / "funbgcex") == []
    assert tool_copy_paths("starfish", different / FOLDERS["bgc_mining"] / "tools" / "starfish") == []

    legacy = tmp_path / "L"
    build(legacy)
    (legacy / "consolidated").mkdir()
    assert stash_tool_copies(legacy / "funbgcex", "funbgcex") == {} and (legacy / "funbgcex" / "results" / "S_results" / "BGCs.csv").is_file()
    migrate_tree(legacy)
    assert (legacy / FOLDERS["work"] / FOLDERS["bgc_mining"] / "funbgcex" / "BGCs.csv").is_file()
    assert (legacy / FOLDERS["work"] / FOLDERS["bgc_mining"] / "starfish" / "metaeukData" / "S.fas").is_file()
    assert not (legacy / FOLDERS["bgc_mining"] / "tools" / "starfish" / "geneFinder" / "metaeukData").exists()
    assert (legacy / FOLDERS["bgc_mining"] / "tools" / "funbgcex" / "allBGCs.csv").is_file()
    assert find_duplicates(legacy) == []


def test_a_symbolic_link_is_not_a_second_stored_copy(tmp_path: Path) -> None:
    from funsuite_bgc_np.results_layout import find_duplicates

    tool = tmp_path / "S" / FOLDERS["bgc_mining"] / "tools" / "fbgm"
    (tool / "prediction_result" / "1").mkdir(parents=True)
    (tool / "prediction_result" / "1" / "putative_BGC.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (tool / "putative_BGC.csv").symlink_to("prediction_result/1/putative_BGC.csv")
    assert find_duplicates(tmp_path / "S") == []


def test_step0_starfishs_per_family_metaeuk_data_is_working_data_in_layout_2_only(tmp_path: Path) -> None:
    """T627: each ``starfish annotate`` of Gene Prediction (``geneFinder/`` for YR, ``families/<family>/``) leaves ``metaeukData/<ome>.fas`` beside the identical
    ``<ome>_<family>.fas``: working data, moved to ``z_work/b_step0_gene_prediction/starfish/<run>/`` by a run (layout 2) and by a migration; a run whose
    folder has no twin keeps it, and a layout-1 tree keeps everything."""
    from funsuite_bgc_np.results_layout import find_duplicates, stash_step0_starfish_copies, step0_starfish_copy_paths

    def build(step_dir: Path, *, nlr_twin: bool = True) -> Path:
        starfish = step_dir / "starfish"
        for run, tag in (("geneFinder", "tyr"), ("families/nlr", "nlr"), ("families/myb", "myb")):
            folder = starfish / run
            (folder / "metaeukData" / "codon").mkdir(parents=True)
            (folder / f"S_{tag}.fas").write_text(f">{tag}\nMK\n", encoding="utf-8")
            twin = tag != "nlr" or nlr_twin
            (folder / "metaeukData" / "S.fas").write_text(f">{tag}\nMK\n" if twin else f">{tag}\nMR\n", encoding="utf-8")
            (folder / "metaeukData" / "codon" / "S.codon.fas").write_text(">c\nATG\n", encoding="utf-8")
        return starfish

    layout2 = tmp_path / "S"
    starfish = build(layout2 / FOLDERS["gene_prediction"])
    (layout2 / FOLDERS["bgc_mining"]).mkdir()
    work = f"{FOLDERS['work']}/{FOLDERS['gene_prediction']}/starfish"
    assert [p.as_posix() for p in step0_starfish_copy_paths(starfish)] == ["geneFinder/metaeukData", "families/myb/metaeukData", "families/nlr/metaeukData"]
    assert stash_step0_starfish_copies(starfish) == {
        "geneFinder/metaeukData": f"{work}/geneFinder/metaeukData",
        "families/myb/metaeukData": f"{work}/families/myb/metaeukData",
        "families/nlr/metaeukData": f"{work}/families/nlr/metaeukData",
    }
    assert (layout2 / work / "families" / "nlr" / "metaeukData" / "codon" / "S.codon.fas").is_file() and not (starfish / "families" / "nlr" / "metaeukData").exists()
    assert (starfish / "families" / "nlr" / "S_nlr.fas").is_file() and find_duplicates(layout2) == []

    different = build(tmp_path / "D" / FOLDERS["gene_prediction"], nlr_twin=False)
    assert [p.as_posix() for p in step0_starfish_copy_paths(different)] == ["geneFinder/metaeukData", "families/myb/metaeukData"]

    legacy = tmp_path / "L"
    old = build(legacy / "gene_prediction")
    (legacy / "consolidated").mkdir()
    assert stash_step0_starfish_copies(old) == {} and (old / "families" / "nlr" / "metaeukData").is_dir()  # layout 1 keeps them
    migrate_tree(legacy)
    assert (legacy / work / "families" / "myb" / "metaeukData" / "S.fas").is_file() and (legacy / work / "geneFinder" / "metaeukData" / "S.fas").is_file()
    assert not (legacy / FOLDERS["gene_prediction"] / "starfish" / "families" / "nlr" / "metaeukData").exists()
    assert (legacy / FOLDERS["gene_prediction"] / "starfish" / "families" / "nlr" / "S_nlr.fas").is_file() and find_duplicates(legacy) == []


def test_metaeuks_dangling_latest_link_is_removed_by_a_run_and_by_a_migration_and_nothing_else_is(tmp_path: Path) -> None:
    """T627: MetaEuk leaves a relative ``latest`` link to the random-named folder it deleted in its tmp directory (starfish's ``geneFinder/``): a run removes it, a
    migration removes it from an older tree and lists it; a ``latest`` that resolves, a dangling link of another name and a regular file are left alone."""
    from funsuite_bgc_np.results_layout import remove_dangling_latest_links

    def build(root: Path) -> Path:
        finder = root / "starfish" / "geneFinder"
        (finder / "kept").mkdir(parents=True)
        (finder / "latest").symlink_to("15526067076206778326")  # the folder MetaEuk removed
        (finder / "families").mkdir()
        (finder / "families" / "latest").symlink_to("../kept")  # resolves: not touched
        (finder / "other").symlink_to("gone")  # dangling, another name: not touched
        (finder / "x").mkdir()
        (finder / "x" / "latest").write_text("a file", encoding="utf-8")
        return root

    run = build(tmp_path / "run")
    assert remove_dangling_latest_links(run) == ["starfish/geneFinder/latest"]
    assert not (run / "starfish" / "geneFinder" / "latest").is_symlink()
    assert (run / "starfish" / "geneFinder" / "families" / "latest").is_symlink() and (run / "starfish" / "geneFinder" / "other").is_symlink()
    assert (run / "starfish" / "geneFinder" / "x" / "latest").is_file() and remove_dangling_latest_links(run) == []

    legacy = build(tmp_path / "L")
    (legacy / "consolidated").mkdir()
    manifest = migrate_tree(legacy)
    assert manifest["removed_dangling_links"] == ["starfish/geneFinder/latest"]
    assert not any(p.is_symlink() and not p.exists() and p.name == "latest" for p in legacy.rglob("latest"))


def test_the_zip_notice_says_a_relative_link_to_a_missing_sibling_is_usually_a_tools_removed_scratch_folder() -> None:
    from funsuite_bgc_np.server.app import missing_entries_notice

    text = missing_entries_notice("S", ["c_step1_bgc_mining/tools/starfish/geneFinder/latest -> 1552 (a link to nothing)"])
    assert "absolute path" in text and "relative link to a sibling that is gone" in text and "scratch folder" in text and "Nothing of the results is lost" in text
