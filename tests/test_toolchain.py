"""The environments and databases a step's tools ran with, captured at the pre-flight and stamped in the step's report (T745).

Everything is a synthetic tree under ``tmp_path``: a fake asset root with a manifest or two, a fake environment prefix with the fingerprint file ``funsuite setup`` writes, and the
health check patched. No host environment, asset root or tool is read, and no tool is started.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_run_record import sample_dir as mining_sample  # noqa: E402

from funsuite_bgc_np import icsbgc, provenance, run_record, setup_tools, tool_assets, toolchain  # noqa: E402
from funsuite_bgc_np.consolidation import consolidate_sample  # noqa: E402
from funsuite_bgc_np.consolidation.models import StepToolchain, ToolchainDatabase, ToolchainEnvironment, ToolchainTool  # noqa: E402
from funsuite_bgc_np.server.pipeline_runner import _record_step_provenance  # noqa: E402
from funsuite_bgc_np.setup_envs import TOOL_ENVS, fingerprint_file  # noqa: E402

FINGERPRINT = "f" * 64


@pytest.fixture
def host(tmp_path, monkeypatch) -> Path:
    """A host with the asset roots under ``tmp_path/third_party`` and one helper environment (DIAMOND's), fingerprinted as ``funsuite setup`` would."""
    third_party = tmp_path / "third_party"
    third_party.mkdir()
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: third_party)
    prefix = tmp_path / "envs" / "funsuite-mibig-blast"
    (prefix / "bin").mkdir(parents=True)
    fingerprint_file(prefix).parent.mkdir(parents=True)
    fingerprint_file(prefix).write_text(f"{FINGERPRINT}  workflow/envs/mibig_blast.yaml\n", encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_MIBIG_BLAST_ENV", str(prefix))
    return third_party


def write_manifest(root: Path, name: str, content: dict | str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = root / name
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path


class TestTheTable:
    @pytest.mark.parametrize(("tool", "source"), [(tool, source) for tool, sources in toolchain.DATABASE_SOURCES.items() for source in sources])
    def test_every_database_source_resolves_to_a_root_and_a_manifest_name(self, tool, source) -> None:
        """A renamed root function or manifest constant fails here and is not silently dropped from the record."""
        root, manifest = source.resolve()
        assert isinstance(root, Path) and manifest.endswith(".json"), tool

    def test_every_tool_of_the_table_is_a_tool_the_pre_flight_knows(self) -> None:
        assert set(toolchain.DATABASE_SOURCES) <= set(setup_tools.KNOWN_TOOLS) | {"pfam", "kcb_mibig5"}

    def test_the_steps_list_their_own_tools_and_not_the_others(self) -> None:
        assert {"mibig_blast", "antismash", "bigscape"} <= toolchain.step_tools("bgc_mining")
        assert {"refhits", "tcdb", "taxdump", "eggnog"} <= toolchain.step_tools("bgc_annotate")
        assert "raichu" in toolchain.step_tools("chemical_structure") and "raichu" not in toolchain.step_tools("bgc_annotate")
        assert {"npclassifier", "chamois"} <= toolchain.step_tools("chemical_classification")
        assert "admet_ai" in toolchain.step_tools("bioactivity_properties")
        assert {"geneml", "minimap2"} <= toolchain.step_tools("gene_prediction")
        assert toolchain.step_tools("curated_join") == frozenset() and toolchain.step_tools("nonsense") == frozenset()


class TestCapture:
    def test_the_environment_and_the_database_a_pre_flight_verified(self, host) -> None:
        manifest = write_manifest(host / "tcdb", "manifest.json", {"snapshot_date": "2026-11-04", "entries": 24279, "files": [{"name": "x"}]})
        entry = toolchain.capture("tcdb", {"ready": True, "versions": {"diamond": "2.2.8", "none": None}})
        assert entry["tool"] == "tcdb" and entry["versions"] == {"diamond": "2.2.8"} and "problems" not in entry
        (env,) = entry["environments"]
        assert env["variable"] == "FUNSUITE_MIBIG_BLAST_ENV" and env["prefix"].endswith("funsuite-mibig-blast")
        assert env["spec_sha256"] == FINGERPRINT and env["spec_file"] == "workflow/envs/mibig_blast.yaml"
        (database,) = entry["databases"]
        assert database == {
            "name": "TCDB", "root": str(host / "tcdb"), "manifest": "manifest.json",
            "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(), "versions": {"snapshot_date": "2026-11-04"},  # only the keys looked for, and only scalars
        }

    def test_a_variable_that_is_not_set_names_no_prefix_and_an_optional_environment_is_left_out(self, host, monkeypatch) -> None:
        monkeypatch.delenv("FUNSUITE_MIBIG_BLAST_ENV")
        assert toolchain.capture("tcdb")["environments"] == [{"variable": "FUNSUITE_MIBIG_BLAST_ENV", "prefix": None, "spec_sha256": None, "spec_file": None}]
        # InterProScan's helpers include native-only and licensed environments: with their variables unset they do not exist on this host, so they are not listed
        listed = {env["variable"] for env in toolchain.capture("interproscan")["environments"]}
        optional = {spec.variable for spec in TOOL_ENVS.values() if spec.variable and (spec.native_only or spec.licensed)}
        assert not listed & optional

    def test_an_environment_created_before_fingerprints_were_recorded_has_a_prefix_and_no_fingerprint(self, host, tmp_path) -> None:
        fingerprint_file(tmp_path / "envs" / "funsuite-mibig-blast").unlink()
        (env,) = toolchain.capture("tcdb")["environments"]
        assert env["prefix"].endswith("funsuite-mibig-blast") and env["spec_sha256"] is None and env["spec_file"] is None

    def test_no_manifest_means_no_database_and_an_unreadable_one_keeps_the_hash_and_states_no_version(self, host) -> None:
        assert toolchain.capture("tcdb")["databases"] == []  # not installed here: nothing is made up
        manifest = write_manifest(host / "tcdb", "manifest.json", "{not json")
        (database,) = toolchain.capture("tcdb")["databases"]
        assert database["manifest_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest() and database["versions"] == {}

    def test_a_licensed_tool_s_manifest_is_read_through_its_package_root(self, host) -> None:
        write_manifest(host / "signalp6", "funsuite_licensed_manifest.json", {"tool": "signalp6", "version": "6.0h", "files": []})
        (database,) = toolchain.capture("signalp6")["databases"]
        assert database["name"] == "SignalP 6" and database["versions"] == {"version": "6.0h"}

    def test_a_tool_with_nothing_to_record_has_empty_lists_and_a_read_that_fails_is_a_problem_not_an_error(self, host, monkeypatch) -> None:
        entry = toolchain.capture("classyfire")
        assert entry == {"tool": "classyfire", "environments": [], "databases": [], "versions": None}

        def broken(self):
            raise OSError("disk gone")

        monkeypatch.setattr(toolchain.DatabaseSource, "resolve", broken)
        entry = toolchain.capture("tcdb")
        assert entry["databases"] == [] and entry["problems"] == ["TCDB: disk gone"]


class TestThePreFlightNotesWhatItVerified:
    def ready(self, monkeypatch, *, ready: bool = True) -> list[str]:
        asked: list[str] = []

        def health(tool_name, **options):
            asked.append(tool_name)
            return {"name": tool_name, "ready": ready, "errors": [] if ready else ["missing"], "versions": {} if tool_name == "classyfire" else {"diamond": "2.2.8"}}

        monkeypatch.setattr(setup_tools, "check_tool_health", health)
        return asked

    def test_ensure_tool_ready_notes_a_tool_that_is_ready_and_not_one_that_is_not(self, host, monkeypatch) -> None:
        write_manifest(host / "tcdb", "manifest.json", {"snapshot_date": "2026-11-04"})
        self.ready(monkeypatch)
        setup_tools.ensure_tool_ready("tcdb")
        assert set(toolchain.verified_tools()) == {"tcdb"}
        toolchain.reset()
        self.ready(monkeypatch, ready=False)
        with pytest.raises(RuntimeError):
            setup_tools.ensure_tool_ready("tcdb")
        assert toolchain.verified_tools() == {}

    def test_ensure_tools_ready_with_notes_the_tools_that_will_run_where_the_step_runs(self, host, monkeypatch) -> None:
        write_manifest(host / "tcdb", "manifest.json", {"snapshot_date": "2026-11-04"})
        self.ready(monkeypatch)
        setup_tools.ensure_tools_ready_with(Path(sys.executable), ["tcdb", "refhits"])
        assert set(toolchain.verified_tools()) == {"tcdb", "refhits"}

    def test_a_step_gets_the_tools_it_lists_and_not_another_step_s(self, host, monkeypatch) -> None:
        write_manifest(host / "tcdb", "manifest.json", {"snapshot_date": "2026-11-04"})
        write_manifest(host / "bigscape", "funsuite_mibig_manifest.json", {"mibig_version": "4.0"})
        self.ready(monkeypatch)
        for tool in ("tcdb", "bigscape", "classyfire"):
            setup_tools.ensure_tool_ready(tool)
        annotate = toolchain.step_toolchain("bgc_annotate")
        assert annotate["method"] == "funsuite-heuristic:preflight-toolchain" and [tool["tool"] for tool in annotate["tools"]] == ["tcdb"]
        assert [tool["tool"] for tool in toolchain.step_toolchain("bgc_mining")["tools"]] == ["bigscape"]
        assert toolchain.step_toolchain("chemical_classification") is None  # classyfire has nothing to record, and nothing else was verified for the step
        assert toolchain.step_toolchain("chemical_structure") is None

    def test_reset_forgets_a_job(self, host, monkeypatch) -> None:
        write_manifest(host / "tcdb", "manifest.json", {"snapshot_date": "2026-11-04"})
        self.ready(monkeypatch)
        setup_tools.ensure_tool_ready("tcdb")
        toolchain.reset()
        assert toolchain.step_toolchain("bgc_annotate") is None

    def test_a_later_pre_flight_replaces_the_entry(self, host, monkeypatch) -> None:
        self.ready(monkeypatch)
        write_manifest(host / "tcdb", "manifest.json", {"snapshot_date": "2026-11-04"})
        setup_tools.ensure_tool_ready("tcdb")
        write_manifest(host / "tcdb", "manifest.json", {"snapshot_date": "2026-12-01"})
        setup_tools.ensure_tool_ready("tcdb")
        assert toolchain.verified_tools()["tcdb"]["databases"][0]["versions"] == {"snapshot_date": "2026-12-01"}


class TestTheStepReportStampsIt:
    def test_the_stamp_adds_the_toolchain_beside_the_code_only_for_a_step_that_has_one(self, host, monkeypatch) -> None:
        write_manifest(host / "tcdb", "manifest.json", {"snapshot_date": "2026-11-04"})
        monkeypatch.setattr(setup_tools, "check_tool_health", lambda tool, **options: {"ready": True, "errors": []})
        setup_tools.ensure_tool_ready("tcdb")
        keys = {"funsuite_commit", "funsuite_dirty", "funsuite_dirty_files"}
        metadata: dict = {}
        provenance.stamp_step(metadata, "bgc_annotate")
        assert set(metadata) == keys | {"toolchain"} and metadata["toolchain"]["tools"][0]["tool"] == "tcdb"
        assert StepToolchain.model_validate(metadata["toolchain"]).tools[0].databases[0].versions == {"snapshot_date": "2026-11-04"}
        assert provenance.step_provenance_of(metadata) == {key: metadata[key] for key in keys}  # the T651 reader is unchanged
        for plain in ("chemical_structure", None):  # a step the process verified nothing for, and a caller that names no step: the bytes are what they were
            metadata = {}
            provenance.stamp_step(metadata, plain)
            assert set(metadata) == keys
        assert set(provenance.step_record()) == keys

    def test_the_six_writers_name_their_own_step(self) -> None:
        source = Path(provenance.__file__).parent
        for relative, step in (
            ("consolidation/etl.py", "BGC_MINING"), ("chemical_structure.py", "CHEMICAL_STRUCTURE"), ("chemical_classification.py", "CHEMICAL_CLASSIFICATION"),
            ("bioactivity_properties.py", "BIOACTIVITY_PROPERTIES"), ("gene_prediction/report.py", "GENE_PREDICTION"), ("bgc_annotate/runner.py", "BGC_ANNOTATE"),
        ):
            calls = [line for line in (source / relative).read_text(encoding="utf-8").splitlines() if "provenance.stamp_step(" in line or "provenance.step_record(" in line]
            assert len(calls) == 1 and (f", {step})" in calls[0] or f"step_record({step})" in calls[0]), (relative, calls)


class TestTheMergeAndTheRunBlock:
    RECORD = {
        "method": "funsuite-heuristic:preflight-toolchain",
        "tools": [
            {
                "tool": "tcdb", "versions": {"diamond": "2.2.8"}, "problems": [],
                "environments": [{"variable": "FUNSUITE_MIBIG_BLAST_ENV", "prefix": "/e/funsuite-mibig-blast", "spec_sha256": FINGERPRINT, "spec_file": "workflow/envs/mibig_blast.yaml"}],
                "databases": [{"name": "TCDB", "root": "/t/tcdb", "manifest": "manifest.json", "manifest_sha256": "a" * 64, "versions": {"snapshot_date": "2026-11-04"}}],
            }
        ],
    }

    def merged(self, metadata) -> tuple[dict, list[str]]:
        toolchains: dict = {}
        warnings: list[str] = []
        _record_step_provenance({}, "bgc_annotate", metadata, "BGC Annotate", warnings, toolchains)
        return toolchains, warnings

    def test_the_merge_copies_a_valid_record_by_step_id(self) -> None:
        toolchains, warnings = self.merged({"toolchain": self.RECORD})
        assert warnings == [] and toolchains == {"bgc_annotate": self.RECORD}

    def test_a_report_written_before_has_no_entry_and_one_that_breaks_the_contract_is_a_warning(self) -> None:
        assert self.merged({"cpus": 1}) == ({}, []) and self.merged(None) == ({}, [])
        toolchains, warnings = self.merged({"toolchain": {"tools": [{"tool": "tcdb", "extra": 1}]}})
        assert toolchains == {} and len(warnings) == 1 and "do not follow the contract" in warnings[0]

    def test_the_models_refuse_unknown_keys(self) -> None:
        for model, payload in ((ToolchainEnvironment, {"variable": "V", "x": 1}), (ToolchainDatabase, {"name": "n", "root": "r", "manifest": "m", "x": 1}), (ToolchainTool, {"tool": "t", "x": 1})):
            with pytest.raises(ValueError):
                model.model_validate(payload)

    def test_the_run_block_lists_each_environment_and_database_once_with_who_used_it(self) -> None:
        other = {**self.RECORD["tools"][0], "tool": "refhits", "databases": []}
        dataset = {"metadata": {"step_toolchain": {"chemical_structure": {"tools": [other]}, "bgc_annotate": self.RECORD}}}
        block = run_record.run_block(dataset)
        (env,) = block["environments"]
        assert env["variable"] == "FUNSUITE_MIBIG_BLAST_ENV" and env["spec_sha256"] == FINGERPRINT and env["tools"] == ["refhits", "tcdb"] and env["steps"] == ["bgc_annotate", "chemical_structure"]
        (database,) = block["databases"]
        assert database["name"] == "TCDB" and database["versions"] == {"snapshot_date": "2026-11-04"} and database["tools"] == ["tcdb"] and database["steps"] == ["bgc_annotate"]

    def test_bgc_mining_s_own_report_carries_its_record_in_its_metadata(self) -> None:
        block = run_record.run_block({"bgcs": [], "metadata": {"toolchain": self.RECORD}})
        assert block["environments"][0]["steps"] == ["bgc_mining"] and block["databases"][0]["steps"] == ["bgc_mining"]

    def test_a_dataset_written_before_records_none_never_a_guess(self) -> None:
        block = run_record.run_block({"bgcs": [], "metadata": {}})
        assert block["environments"] is None and block["databases"] is None
        assert toolchain.run_block_parts({}) == {"environments": None, "databases": None}


class TestAMiningToolRecordsItsOwnPreFlight:
    """T748: under Snakemake the BGC Mining report is written by ``funsuite consolidate``, which verifies the MIBiG search, BiG-SCAPE and CoreFinder; the other mining tools are verified in
    the processes of their own rules. Each of those writes its pre-flight beside its results when it has run, and the consolidation adds what it finds to its report's ``toolchain``."""

    @staticmethod
    def prefix(tmp_path: Path, name: str, variable: str, monkeypatch, fingerprint: str) -> Path:
        prefix = tmp_path / "envs" / name
        (prefix / "bin").mkdir(parents=True)
        fingerprint_file(prefix).parent.mkdir(parents=True)
        fingerprint_file(prefix).write_text(f"{fingerprint}  workflow/envs/{name}.yaml\n", encoding="utf-8")
        monkeypatch.setenv(variable, str(prefix))
        return prefix

    @staticmethod
    def verify(monkeypatch, *tools: str) -> None:
        monkeypatch.setattr(setup_tools, "check_tool_health", lambda tool, **options: {"ready": True, "errors": [], "versions": {tool: "1.0"}})
        for tool in tools:
            setup_tools.ensure_tool_ready(tool)

    def rule_process(self, tmp_path: Path, root: Path, monkeypatch) -> dict[str, Path]:
        """What the rules of f-BGM and starfish leave: each process verified its own tool, ran, wrote its record, and ended (the next process starts from nothing)."""
        prefixes = {
            "fbgm": self.prefix(tmp_path, "funsuite-fbgm", "FUNSUITE_FBGM_ENV", monkeypatch, "1" * 64),
            "starfish": self.prefix(tmp_path, "funsuite-starfish-toolkit", "FUNSUITE_STARFISH_ENV", monkeypatch, "2" * 64),
        }
        for tool in prefixes:
            self.verify(monkeypatch, tool)
            assert toolchain.write_tool_record(root / tool, tool) == root / tool / toolchain.TOOL_RECORD_FILE
            toolchain.reset()
        return prefixes

    def test_the_record_is_a_file_beside_the_results_that_the_antismash_readers_do_not_glob(self, tmp_path, monkeypatch) -> None:
        self.prefix(tmp_path, "funsuite-fbgm", "FUNSUITE_FBGM_ENV", monkeypatch, "1" * 64)
        self.verify(monkeypatch, "fbgm")
        path = toolchain.write_tool_record(tmp_path, "FBGM ")
        assert path == tmp_path / toolchain.TOOL_RECORD_FILE and not path.name.endswith(".json")  # antiSMASH's directory is globbed for *.json
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["method"] == toolchain.TOOLCHAIN_METHOD and data["tool"] == "fbgm" and data["environments"][0]["spec_sha256"] == "1" * 64
        assert toolchain.read_tool_record(tmp_path) == {key: value for key, value in data.items() if key != "method"} | {}

    def test_a_tool_this_process_did_not_verify_or_that_has_nothing_to_record_writes_nothing(self, tmp_path, monkeypatch) -> None:
        assert toolchain.write_tool_record(tmp_path, "fbgm") is None and not list(tmp_path.iterdir())
        monkeypatch.setattr(setup_tools, "check_tool_health", lambda tool, **options: {"ready": True, "errors": []})
        setup_tools.ensure_tool_ready("classyfire")  # no environment, no database, no probed version
        assert toolchain.write_tool_record(tmp_path, "classyfire") is None and not list(tmp_path.iterdir())

    def test_an_unwritable_directory_is_no_failure(self, tmp_path, monkeypatch) -> None:
        self.prefix(tmp_path, "funsuite-fbgm", "FUNSUITE_FBGM_ENV", monkeypatch, "1" * 64)
        self.verify(monkeypatch, "fbgm")
        assert toolchain.write_tool_record(tmp_path / "missing" / "dir", "fbgm") is None

    @pytest.mark.parametrize(
        "content",
        [None, "not json", "[]", json.dumps({"method": "other", "tool": "fbgm"}), json.dumps({"method": toolchain.TOOLCHAIN_METHOD, "tool": "fbgm", "surprise": 1}),
         json.dumps({"method": toolchain.TOOLCHAIN_METHOD, "environments": []})],
    )
    def test_a_missing_or_broken_record_is_not_recorded_and_never_an_error(self, tmp_path, content) -> None:
        if content is not None:
            (tmp_path / toolchain.TOOL_RECORD_FILE).write_text(content, encoding="utf-8")
        assert toolchain.read_tool_record(tmp_path) is None

    def test_the_consolidation_lists_the_environments_the_rules_of_the_tools_recorded(self, tmp_path, monkeypatch) -> None:
        root = mining_sample(tmp_path)
        prefixes = self.rule_process(tmp_path, root, monkeypatch)
        assert toolchain.verified_tools() == {}  # the consolidating process verified none of them
        report = consolidate_sample(sample_dir=root, run_mibig_blast=False, run_bigscape=False)
        record = StepToolchain.model_validate(report.metadata["toolchain"])
        assert [tool.tool for tool in record.tools] == ["fbgm", "starfish"]
        by_tool = {tool.tool: tool for tool in record.tools}
        for name, prefix in prefixes.items():
            (environment,) = by_tool[name].environments
            assert (environment.prefix, environment.spec_sha256) == (str(prefix), {"fbgm": "1" * 64, "starfish": "2" * 64}[name])
            assert by_tool[name].versions == {name: "1.0"}
        # the file the web and the manifest read is the same record
        on_disk = json.loads((root / "consolidated" / "fungi_bgc_consolidated.json").read_text(encoding="utf-8"))["metadata"]["toolchain"]
        assert on_disk == report.metadata["toolchain"]
        block = run_record.run_block({"bgcs": [], "metadata": {"toolchain": on_disk}})
        assert {env["variable"] for env in block["environments"]} == {"FUNSUITE_FBGM_ENV", "FUNSUITE_STARFISH_ENV"}

    def test_a_tree_written_before_records_none_and_gains_no_key(self, tmp_path, monkeypatch) -> None:
        report = consolidate_sample(sample_dir=mining_sample(tmp_path), run_mibig_blast=False, run_bigscape=False)
        assert "toolchain" not in report.metadata  # "not recorded", never inferred

    def test_a_tool_the_consolidating_process_verified_keeps_its_own_entry(self, tmp_path, monkeypatch) -> None:
        root = mining_sample(tmp_path)
        self.rule_process(tmp_path, root, monkeypatch)
        own = self.prefix(tmp_path, "own-fbgm", "FUNSUITE_FBGM_ENV", monkeypatch, "3" * 64)
        self.verify(monkeypatch, "fbgm")
        report = consolidate_sample(sample_dir=root, run_mibig_blast=False, run_bigscape=False)
        by_tool = {tool["tool"]: tool for tool in report.metadata["toolchain"]["tools"]}
        assert sorted(by_tool) == ["fbgm", "starfish"]
        assert by_tool["fbgm"]["environments"][0]["prefix"] == str(own) and by_tool["fbgm"]["environments"][0]["spec_sha256"] == "3" * 64
        assert by_tool["starfish"]["environments"][0]["spec_sha256"] == "2" * 64

    def test_only_the_directories_the_consolidation_read_are_listed(self, tmp_path, monkeypatch) -> None:
        root = mining_sample(tmp_path)
        self.rule_process(tmp_path, root, monkeypatch)
        report = consolidate_sample(sample_dir=root, run_mibig_blast=False, run_bigscape=False, only=["fbgm"])  # the rule declares fbgm alone: starfish's directory is an earlier run's
        assert [tool["tool"] for tool in report.metadata["toolchain"]["tools"]] == ["fbgm"]

    def test_add_recorded_tools_keeps_the_steps_tools_and_a_sorted_list(self) -> None:
        env = {"variable": "V", "prefix": "/p", "spec_sha256": "a" * 64, "spec_file": None}
        record = {"tool": "fbgm", "environments": [env], "databases": [], "versions": None}
        metadata: dict = {}
        toolchain.add_recorded_tools(metadata, "bgc_mining", [None, {**record, "tool": "tcdb"}, {**record, "environments": []}])  # another step's tool, nothing to record
        assert metadata == {}
        toolchain.add_recorded_tools(metadata, "bgc_mining", [{**record, "tool": "starfish"}, record, record])
        assert [tool["tool"] for tool in metadata["toolchain"]["tools"]] == ["fbgm", "starfish"] and metadata["toolchain"]["method"] == toolchain.TOOLCHAIN_METHOD

    def test_the_six_mining_tools_write_their_record_under_their_own_name(self) -> None:
        source = Path(provenance.__file__).parent
        for relative, tool in (("mining.py", "antismash"), ("fbgm.py", "fbgm"), ("funbgcex.py", "funbgcex"), ("cassis.py", "cassis"), ("icsbgc.py", "icsbgc"), ("starfish.py", "starfish")):
            text = (source / relative).read_text(encoding="utf-8")
            calls = [line for line in text.splitlines() if "write_tool_record(" in line and not line.lstrip().startswith(("def ", "from ", "#"))]
            assert calls and all(f'"{tool}")' in line for line in calls), (relative, calls)
        assert toolchain.step_tools("bgc_mining") >= {"antismash", "fbgm", "funbgcex", "cassis", "icsbgc", "starfish"}

    def test_the_icsbgc_manifest_is_followed_by_its_record(self, tmp_path, monkeypatch) -> None:
        self.prefix(tmp_path, "funsuite-icsbgc", "FUNSUITE_ICSBGC_ENV", monkeypatch, "4" * 64)
        self.verify(monkeypatch, "icsbgc")
        out = tmp_path / "icsbgc"
        out.mkdir()
        manifest = icsbgc._write_run_manifest(out, "S", {}, [])
        assert manifest.is_file() and toolchain.read_tool_record(out)["tool"] == "icsbgc"
