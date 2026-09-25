"""Tests for modular tool registry and swappable tool execution."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from funsuite_bgc_np.base import BaseTool, ToolRegistry
from funsuite_bgc_np.mining import discover_bgcs


class DummyStep1Tool(BaseTool):
    name = "dummy1"
    step = 1
    step_name = "BGC Mining (Identification and Annotation)"
    description = "Dummy Step 1 tool"

    def check_dependencies(self) -> bool:
        return True

    def run(
        self, input_path: str | Path, output_dir: str | Path, **kwargs: object
    ) -> Path:
        out = Path(output_dir) / Path(input_path).name
        out.mkdir(parents=True, exist_ok=True)
        (out / "dummy1.out").touch()
        return out


class DummyStep2Tool(BaseTool):
    name = "dummy2"
    step = 2
    step_name = "Chemical Structure Prediction"
    description = "Dummy Step 2 tool"

    def check_dependencies(self) -> bool:
        return True

    def run(
        self, input_path: str | Path, output_dir: str | Path, **kwargs: object
    ) -> Path:
        out = Path(output_dir) / Path(input_path).name
        out.mkdir(parents=True, exist_ok=True)
        (out / "dummy2.out").touch()
        return out


def test_tool_registry_registration_and_lookup() -> None:
    reg = ToolRegistry()
    tool1 = DummyStep1Tool()
    tool2 = DummyStep2Tool()

    reg.register(tool1)
    reg.register(tool2)

    assert reg.get("dummy1") is tool1
    assert reg.get("DUMMY1") is tool1
    assert reg.get("dummy2") is tool2

    with pytest.raises(KeyError, match="Tool 'unknown' is not registered"):
        reg.get("unknown")


def test_tool_registry_list_by_step() -> None:
    reg = ToolRegistry()
    t1 = DummyStep1Tool()
    t2 = DummyStep2Tool()
    reg.register(t1)
    reg.register(t2)

    assert reg.list_tools() == [t1, t2]
    assert reg.list_tools(step=1) == [t1]
    assert reg.list_tools(step=2) == [t2]
    assert reg.list_tools(step=3) == []


def test_resolve_tools_for_step() -> None:
    reg = ToolRegistry()
    t1 = DummyStep1Tool()
    t2 = DummyStep2Tool()
    reg.register(t1)
    reg.register(t2)

    # Resolve from comma-separated string
    assert reg.resolve_tools_for_step(step=1, requested="dummy1") == [t1]

    # Resolve 'all' keyword
    assert reg.resolve_tools_for_step(step=1, requested="all") == [t1]
    assert reg.resolve_tools_for_step(step=1, requested=["all"]) == [t1]

    # Wrong step raises ValueError
    with pytest.raises(ValueError, match="belongs to Step 2, not Step 1"):
        reg.resolve_tools_for_step(step=1, requested="dummy2")


def test_step1_canonical_tool_order() -> None:
    """Verify all Step 1 tools are registered and sorted in canonical biological order."""
    import importlib

    for mod in (
        "funsuite_bgc_np.cassis",
        "funsuite_bgc_np.corefinder",
        "funsuite_bgc_np.fbgm",
        "funsuite_bgc_np.funbgcex",
        "funsuite_bgc_np.icsbgc",
        "funsuite_bgc_np.mining",
        "funsuite_bgc_np.starfish",
        "funsuite_bgc_np.toucan",
    ):
        importlib.import_module(mod)

    from funsuite_bgc_np.base import STEP_TOOL_ORDER, registry

    step1_tools = [t for t in registry.list_tools(step=1) if t.name in STEP_TOOL_ORDER[1]]
    tool_names = [t.name for t in step1_tools]

    expected_order = [
        "antismash",
        "fbgm",
        "toucan",
        "funbgcex",
        "smips",
        "cassis",
        "icsbgc",
        "starfish",
        "corefinder",
    ]
    assert tool_names == expected_order
    assert STEP_TOOL_ORDER[1] == expected_order

    # Check resolve_tools_for_step respects canonical ordering even when requested out of order
    resolved = registry.resolve_tools_for_step(
        step=1, requested="starfish,cassis,corefinder,antismash"
    )
    assert [t.name for t in resolved] == [
        "antismash",
        "cassis",
        "starfish",
        "corefinder",
    ]


def test_corefinder_tool_step1_properties() -> None:
    import importlib

    importlib.import_module("funsuite_bgc_np.corefinder")
    from funsuite_bgc_np.base import registry

    tool = registry.get("corefinder")
    assert tool.step == 1
    assert tool.step_name == "BGC Identification"
    assert "corefinder" in tool.name.lower()



def test_resolve_tool_output_dir() -> None:
    from funsuite_bgc_np.base import resolve_tool_output_dir

    # Case 1: already <root>/<sample>/<tool>
    res1 = resolve_tool_output_dir("data/sample_01", "results/sample_01/antismash", "antismash")
    assert res1 == Path("results/sample_01/antismash").resolve()

    # Case 2: output_dir is <root>/<sample>
    res2 = resolve_tool_output_dir("data/sample_01", "results/sample_01", "antismash")
    assert res2 == Path("results/sample_01/antismash").resolve()

    # Case 3: output_dir ends with tool name e.g. results/antismash
    res3 = resolve_tool_output_dir("data/sample_01", "results/antismash", "antismash")
    assert res3 == Path("results/sample_01/antismash").resolve()

    # Case 4: output_dir is generic root e.g. results
    res4 = resolve_tool_output_dir("data/sample_01", "results", "antismash")
    assert res4 == Path("results/sample_01/antismash").resolve()

    # Case 5: input is region file
    res5 = resolve_tool_output_dir("sample_01.region001.gbk", "results", "corefinder")
    assert res5 == Path("results/sample_01/corefinder").resolve()

    # Case 6: input is previous tool output dir
    res6 = resolve_tool_output_dir("results/sample_01/antismash", "results", "corefinder")
    assert res6 == Path("results/sample_01/corefinder").resolve()

    # Case 7: input is dotted accession folder (e.g. NC_007194.1)
    res7 = resolve_tool_output_dir("data/genomes/NC_007194.1", "results", "antismash")
    assert res7 == Path("results/NC_007194.1/antismash").resolve()

    # Case 8: input is dotted accession folder with explicit tool output dir (must not double nest)
    res8 = resolve_tool_output_dir(
        "data/genomes/NC_007194.1", "results/NC_007194.1/antismash", "antismash"
    )
    assert res8 == Path("results/NC_007194.1/antismash").resolve()

    res9 = resolve_tool_output_dir(
        "data/genomes/NC_007194.1", "results/NC_007194.1/corefinder", "corefinder"
    )
    assert res9 == Path("results/NC_007194.1/corefinder").resolve()


def test_discover_bgcs_with_single_and_multiple_tools(tmp_path: Path) -> None:
    sample = tmp_path / "sample_01"
    sample.mkdir()
    (sample / "sample.gbk").touch()

    out_root = tmp_path / "results"

    with (
        patch(
            "funsuite_bgc_np.mining.run_antismash",
            return_value=out_root / "sample_01" / "antismash",
        ) as mock_as,
        patch(
            "funsuite_bgc_np.fbgm.run_fbgm",
            return_value=out_root / "sample_01" / "fbgm",
        ) as mock_fbgm,
        patch(
            "funsuite_bgc_np.funbgcex.run_funbgcex",
            return_value=out_root / "sample_01" / "funbgcex",
        ) as mock_funbgcex,
        patch(
            "funsuite_bgc_np.icsbgc.run_icsbgc",
            return_value=out_root / "sample_01" / "icsbgc",
        ) as mock_icsbgc,
    ):
        # 1. Run antismash only
        single_res = discover_bgcs([sample], output_dir=out_root, tools="antismash")
        assert single_res == [out_root / "sample_01" / "antismash"]
        mock_as.assert_called_once()
        mock_fbgm.assert_not_called()
        mock_funbgcex.assert_not_called()
        mock_icsbgc.assert_not_called()

        mock_as.reset_mock()
        mock_fbgm.reset_mock()
        mock_funbgcex.reset_mock()
        mock_icsbgc.reset_mock()

        # 2. Run both antismash and fbgm
        multi_res = discover_bgcs([sample], output_dir=out_root, tools="antismash,fbgm")
        assert isinstance(multi_res, dict)
        assert "antismash" in multi_res
        assert "fbgm" in multi_res
        mock_as.assert_called_once()
        mock_fbgm.assert_called_once()
        mock_funbgcex.assert_not_called()
        mock_icsbgc.assert_not_called()

        mock_as.reset_mock()
        mock_fbgm.reset_mock()
        mock_funbgcex.reset_mock()
        mock_icsbgc.reset_mock()

        # 3. Run funbgcex
        funbgcex_res = discover_bgcs([sample], output_dir=out_root, tools="funbgcex")
        assert funbgcex_res == [out_root / "sample_01" / "funbgcex"]
        mock_as.assert_not_called()
        mock_fbgm.assert_not_called()
        mock_funbgcex.assert_called_once()
        mock_icsbgc.assert_not_called()

        mock_as.reset_mock()
        mock_fbgm.reset_mock()
        mock_funbgcex.reset_mock()
        mock_icsbgc.reset_mock()

        # 4. Run icsbgc
        icsbgc_res = discover_bgcs([sample], output_dir=out_root, tools="icsbgc")
        assert icsbgc_res == [out_root / "sample_01" / "icsbgc"]
        mock_as.assert_not_called()
        mock_fbgm.assert_not_called()
        mock_funbgcex.assert_not_called()
        mock_icsbgc.assert_called_once()


def test_check_tool_health_antismash() -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    with (
        patch(
            "funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/antismash"
        ),
        patch(
            "funsuite_bgc_np.setup_tools.check_antismash_databases", return_value=True
        ),
        patch("funsuite_bgc_np.setup_tools.check_nrpys_import", return_value=None),
    ):
        health = check_tool_health("antismash")
        assert health["ready"] is True
        assert health["binaries"]["antismash"] is True
        assert health["assets"]["databases"] is True
        assert health["packages"]["nrpys"] is True

    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
        patch(
            "funsuite_bgc_np.setup_tools.check_antismash_databases", return_value=False
        ),
        patch("funsuite_bgc_np.setup_tools.check_nrpys_import", return_value=None),
    ):
        health = check_tool_health("antismash")
        assert health["ready"] is False
        assert len(health["errors"]) >= 2


def test_check_tool_health_antismash_reports_broken_nrpys_without_installing() -> None:
    """A broken nrpys build is a pre-flight failure, never repaired with pip (T05)."""
    from funsuite_bgc_np.setup_tools import check_tool_health

    with (
        patch(
            "funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/antismash"
        ),
        patch(
            "funsuite_bgc_np.setup_tools.check_antismash_databases", return_value=True
        ),
        patch(
            "funsuite_bgc_np.setup_tools.check_nrpys_import",
            return_value="nrpys (antiSMASH NRPS/PKS predictor) cannot be imported: dlopen",
        ),
        patch("subprocess.run") as run,
    ):
        health = check_tool_health("antismash")

    assert health["ready"] is False
    assert health["packages"]["nrpys"] is False
    assert any("nrpys" in err for err in health["errors"])
    run.assert_not_called()


def test_check_tool_health_corefinder(tmp_path: Path) -> None:
    from funsuite_bgc_np.corefinder import ESM_FILES, esm_snapshot_dir
    from funsuite_bgc_np.setup_tools import check_tool_health

    packages_present = patch(
        "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=MagicMock()
    )
    assets_here = patch(
        "funsuite_bgc_np.setup_tools.corefinder_assets_dir", return_value=tmp_path
    )
    pin_ok = patch("funsuite_bgc_np.setup_tools.transformers_pin_error", return_value=None)

    # Incomplete assets: source, classifier and ESM-2 snapshot are all reported
    with assets_here, packages_present, pin_ok:
        health = check_tool_health("corefinder")
        assert health["ready"] is False
        assert health["assets"] == {"source": False, "model": False, "esm2": False}
        assert any("ESM-2 embedder snapshot missing" in err for err in health["errors"])

    # Complete assets (the layout funsuite setup produces)
    (tmp_path / "source").mkdir(parents=True)
    (tmp_path / "source" / "main.py").touch()
    classifier = tmp_path / "model" / "corefinder_model"
    classifier.mkdir(parents=True)
    (classifier / "config.json").touch()
    (classifier / "pytorch_model.bin").touch()
    snapshot = esm_snapshot_dir(tmp_path)
    snapshot.mkdir(parents=True)
    for name in ESM_FILES:
        (snapshot / name).touch()

    with assets_here, packages_present, pin_ok:
        health = check_tool_health("corefinder")
        assert health["ready"] is True
        assert health["assets"] == {"source": True, "model": True, "esm2": True}
        assert health["packages"]["pandas"] is True
        assert health["packages"]["setuptools<81"] is True

    # An unpinned transformers (>=5) is a pre-flight failure even with every asset present
    with (
        assets_here,
        packages_present,
        patch(
            "funsuite_bgc_np.setup_tools.transformers_pin_error",
            return_value="transformers 5.16.1 is installed, but CoreFinder is pinned to transformers<5",
        ),
    ):
        health = check_tool_health("corefinder")
        assert health["ready"] is False
        assert any("pinned to transformers<5" in err for err in health["errors"])


def test_check_tool_health_fbgm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import funsuite_bgc_np.fbgm as fbgm_module
    from funsuite_bgc_np.setup_tools import check_tool_health

    monkeypatch.setenv("FUNSUITE_FBGM_DIR", str(tmp_path))
    monkeypatch.delenv("FBGM_SCRIPT", raising=False)
    monkeypatch.setattr(fbgm_module, "_find_augustus_config_path", lambda: "/aug/config")
    find_spec = patch(
        "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=MagicMock()
    )

    with find_spec:
        health = check_tool_health("fbgm")
    assert health["ready"] is False
    assert health["assets"]["source"] is False

    # The layout `funsuite bootstrap-fbgm` leaves: pinned clone with the compatibility edits,
    # Figshare model and Pfam files linked beside f-bgm.py.
    source = tmp_path / "source"
    (source / "src" / "input_processing").mkdir(parents=True)
    (source / "f-bgm.py").touch()
    for relative, _old, new in fbgm_module.FBGM_COMPAT_PATCHES:
        (source / relative).write_text(new, encoding="utf-8")
    model = source / "model" / "f-BGM"
    model.mkdir(parents=True)
    for name in fbgm_module.FBGM_MODEL_FILES:
        (model / name).touch()
    for index in range(fbgm_module.FBGM_SUBMODELS):
        (model / str(index)).mkdir()
    (source / "external_file").mkdir()
    for name in fbgm_module.FBGM_EXTERNAL_FILES:
        (source / "external_file" / name).touch()

    monkeypatch.setattr(fbgm_module, "fbgm_source_commit", lambda _d: "0" * 40)
    with find_spec:
        health = check_tool_health("fbgm")
    assert health["ready"] is False  # clone not at the pinned commit
    assert health["assets"]["model"] is True
    assert any("not the pinned" in error for error in health["errors"])

    monkeypatch.setattr(fbgm_module, "fbgm_source_commit", lambda _d: fbgm_module.FBGM_COMMIT)
    with find_spec:
        health = check_tool_health("fbgm")
    assert health["ready"] is True


def test_check_tool_health_funbgcex(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # When missing binaries or assets
    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
        ),
        patch("funsuite_bgc_np.setup_tools.funbgcex_package_problem", return_value=None),
        patch("funsuite_bgc_np.setup_tools.check_funbgcex_assets", return_value=False),
    ):
        health = check_tool_health("funbgcex")
        assert health["ready"] is False
        assert len(health["errors"]) >= 3
        assert health["assets"]["databases"] is False

    # Package absent (root env): its wheel carries the databases, so only the package is
    # reported and setup defers the tool to workflow/envs/funbgcex.yaml (T47).
    from funsuite_bgc_np.setup_tools import _only_packages_missing

    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/tool"),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.funbgcex_package_problem",
            return_value="FunBGCeX package (funbgcex==1.0.1) is not installed.",
        ),
        patch("funsuite_bgc_np.setup_tools.check_funbgcex_assets") as assets_check,
    ):
        health = check_tool_health("funbgcex")
        assert health["ready"] is False
        assert health["packages"]["funbgcex"] is False
        assert "databases" not in health["assets"]
        assets_check.assert_not_called()
        assert _only_packages_missing(health)

    # When all present
    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/tool"),
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.funbgcex_package_problem", return_value=None),
        patch("funsuite_bgc_np.setup_tools.check_funbgcex_assets", return_value=True),
    ):
        health = check_tool_health("funbgcex")
        assert health["ready"] is True


def test_check_tool_health_icsbgc(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # When missing assets
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
        ),
        patch("funsuite_bgc_np.setup_tools.check_icsbgc_assets", return_value=False),
    ):
        health = check_tool_health("icsbgc")
        assert health["ready"] is False
        assert len(health["errors"]) >= 1

    # Assets present, nothing on PATH: NOT ready. cassis.pl delimits every anchor (T36), so
    # the CASSIS stack (clone, perl + modules, meme/fimo) is part of the gate, like for
    # `cassis`; `hmmpress` stays informational.
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_icsbgc_assets", return_value=True),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
        patch("funsuite_bgc_np.setup_tools.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.setup_tools.upstream_cassis_meme_script", return_value=None),
        patch(
            "funsuite_bgc_np.setup_tools.find_meme_binaries",
            return_value={"meme": None, "fimo": None},
        ),
    ):
        health = check_tool_health("icsbgc")
        assert health["ready"] is False
        assert health["binaries"] == {"perl": False, "meme": False, "fimo": False, "hmmpress": False}
        assert health["assets"]["models_and_databases"] is False
        assert any("CASSIS clone" in e for e in health["errors"])
        assert any("'perl'" in e for e in health["errors"])
        assert any("'meme'" in e for e in health["errors"]) and any("'fimo'" in e for e in health["errors"])

    # When all present
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_icsbgc_assets", return_value=True),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/tool"),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_script",
            return_value=Path("/repo/third_party/cassis/cassis.pl"),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_meme_script",
            return_value=Path("/repo/third_party/cassis/cassis_meme.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch(
            "funsuite_bgc_np.setup_tools.find_meme_binaries",
            return_value={"meme": "/bin/meme", "fimo": "/bin/fimo"},
        ),
    ):
        health = check_tool_health("icsbgc")
        assert health["ready"] is True
        assert health["errors"] == []
        assert health["binaries"] == {"perl": True, "meme": True, "fimo": True, "hmmpress": True}
        assert health["assets"]["perl_modules"] is True


def test_check_tool_health_toucan(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # When missing assets
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
        ),
        patch("funsuite_bgc_np.setup_tools.check_toucan_assets", return_value=False),
    ):
        health = check_tool_health("toucan")
        assert health["ready"] is False
        assert len(health["errors"]) >= 1

    # When all present
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_toucan_assets", return_value=True),
    ):
        health = check_tool_health("toucan")
        assert health["ready"] is True


def test_check_tool_health_cassis(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    # When missing assets
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
        ),
        patch("funsuite_bgc_np.setup_tools.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.setup_tools.upstream_cassis_meme_script", return_value=None),
    ):
        health = check_tool_health("cassis")
        assert health["ready"] is False
        assert len(health["errors"]) >= 1

    # Assets present but MEME/FIMO absent: not ready
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_script",
            return_value=Path("/opt/cassis/cassis.pl"),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_meme_script",
            return_value=Path("/opt/cassis/cassis_meme.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
    ):
        health = check_tool_health("cassis")
        assert health["ready"] is False
        # T32: the CASSIS gate needs perl (cassis.pl) and the MEME Suite.
        assert health["binaries"] == {"perl": False, "meme": False, "fimo": False}
        assert any("'fimo'" in err for err in health["errors"])

    # When all present (T32: clone with both scripts, perl with every module, meme/fimo)
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_script",
            return_value=Path("/opt/cassis/cassis.pl"),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_meme_script",
            return_value=Path("/opt/cassis/cassis_meme.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/tool"),
    ):
        health = check_tool_health("cassis")
        assert health["ready"] is True
        assert health["binaries"] == {"perl": True, "meme": True, "fimo": True}


#: ``check_interproscan`` results for the SMIPS gate tests (the checks themselves are covered in
#: tests/test_cassis.py).
_IPR_READY: dict[str, list[str]] = {
    "interproscan_pipeline": [],
    "interproscan_data": [],
    "interproscan_containers": [],
    "nextflow": [],
}
_IPR_MISSING: dict[str, list[str]] = {
    **_IPR_READY,
    "interproscan_pipeline": [
        (
            "InterProScan 6.0.2.2 not installed in /repo/third_party/interproscan-6.0.2.2 ... "
            "(--interproscan-tsv)"
        )
    ],
}


def test_check_tool_health_smips_requires_perl_smips_pl_and_interproscan() -> None:
    """T35/T80: the SMIPS gate is perl (< 5.24) loading and compiling smips.pl, plus InterProScan 6."""
    from funsuite_bgc_np.setup_tools import check_tool_health

    # Nothing on PATH, no clone: every piece reported, none silently skipped
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.upstream_smips_script", return_value=None),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
        patch("funsuite_bgc_np.setup_tools.check_interproscan", return_value=_IPR_MISSING),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is False
    assert health["binaries"] == {"perl": False, "nextflow": True}
    assert health["assets"]["models_and_databases"] is False
    assert health["assets"]["interproscan_pipeline"] is False
    assert "interproscan_data" not in health["assets"]  # not evaluated without an install
    assert any("third_party/smips/smips.pl" in err for err in health["errors"])
    assert any("'perl'" in err and "smips.yaml" in err for err in health["errors"])
    assert any("InterProScan 6.0.2.2 not installed" in err and "--interproscan-tsv" in err for err in health["errors"])

    # perl present but too new for smips.pl: the compile diagnostic is the error
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_smips_script",
            return_value=Path("/opt/smips/smips.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/opt/perl5.34/bin/perl"),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch(
            "funsuite_bgc_np.setup_tools.smips_pl_compile_error",
            return_value="Experimental keys on scalar is now forbidden at smips.pl line 515.",
        ),
        patch("funsuite_bgc_np.setup_tools.check_interproscan", return_value=_IPR_READY),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is False
    assert health["binaries"] == {"perl": True, "nextflow": True}
    assert health["assets"]["smips_pl_compiles"] is False
    assert any("keys on scalar" in err and "5.24" in err for err in health["errors"])

    # Missing modules are named, and InterProScan is required for readiness
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_smips_script",
            return_value=Path("/opt/smips/smips.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/opt/perl/bin/perl"),
        patch(
            "funsuite_bgc_np.setup_tools.check_cassis_perl_modules",
            return_value=["Sort::Naturally", "Text::Autoformat"],
        ),
        patch("funsuite_bgc_np.setup_tools.check_interproscan", return_value=_IPR_MISSING),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is False
    assert health["assets"]["perl_modules"] is False
    assert any("Sort::Naturally, Text::Autoformat" in err for err in health["errors"])

    # Everything present
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_smips_script",
            return_value=Path("/opt/smips/smips.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/opt/perl/bin/perl"),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch("funsuite_bgc_np.setup_tools.smips_pl_compile_error", return_value=None),
        patch("funsuite_bgc_np.setup_tools.check_interproscan", return_value=_IPR_READY),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is True
    assert health["errors"] == []
    assert health["binaries"] == {"perl": True, "nextflow": True}
    assert health["assets"] == {
        "models_and_databases": True,
        "perl_modules": True,
        "smips_pl_compiles": True,
        "interproscan_pipeline": True,
        "interproscan_data": True,
        "interproscan_containers": True,
    }

    # T80: the release, the data, the images and Nextflow are each part of the gate
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_smips_script",
            return_value=Path("/opt/smips/smips.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/opt/perl/bin/perl"),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
        patch("funsuite_bgc_np.setup_tools.smips_pl_compile_error", return_value=None),
        patch(
            "funsuite_bgc_np.setup_tools.check_interproscan",
            return_value={
                "interproscan_pipeline": ["The InterProScan pipeline in /opt/ipr has release 6.0.1"],
                "interproscan_data": ["InterPro 110.0 data missing (/opt/ipr/data/...)"],
                "interproscan_containers": ["InterProScan images missing: interpro/hmmer:3.3"],
                "nextflow": ["'/usr/bin/nextflow' is Nextflow 24.10.5"],
            },
        ),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is False
    assert health["binaries"] == {"perl": True, "nextflow": False}
    assert health["assets"]["interproscan_pipeline"] is False
    assert health["assets"]["interproscan_data"] is False
    assert health["assets"]["interproscan_containers"] is False
    assert health["errors"] == [
        "The InterProScan pipeline in /opt/ipr has release 6.0.1",
        "InterPro 110.0 data missing (/opt/ipr/data/...)",
        "InterProScan images missing: interpro/hmmer:3.3",
        "'/usr/bin/nextflow' is Nextflow 24.10.5",
    ]


def test_check_tool_health_starfish_requires_toolkit_binaries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    monkeypatch.delenv("FUNSUITE_STARFISH_ENV", raising=False)  # PATH lookup (T79)
    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_starfish_assets", return_value=True),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None),
    ):
        health = check_tool_health("starfish")
        assert health["ready"] is False
        assert health["binaries"]["starfish"] is False
        # T30: the binaries starfish annotate checks for (main/annotate:85) all gate;
        # cnef (flank) and blastn (insert/extend) are out of the single-genome scope.
        assert set(health["binaries"]) == {"starfish", "metaeuk", "hmmsearch", "bedtools"}
        assert [err.split(". ", 1)[0] for err in health["errors"]] == [
            "starfish requires starfish, metaeuk, hmmsearch, bedtools on PATH"
        ]

    # Only the out-of-scope binaries missing: still ready
    def which_core_only(binary: str) -> str | None:
        return "/bin/" + binary if binary in ("starfish", "metaeuk", "hmmsearch", "bedtools") else None

    with (
        patch(
            "funsuite_bgc_np.setup_tools.importlib.util.find_spec",
            return_value=MagicMock(),
        ),
        patch("funsuite_bgc_np.setup_tools.check_starfish_assets", return_value=True),
        patch("funsuite_bgc_np.setup_tools.shutil.which", side_effect=which_core_only),
    ):
        health = check_tool_health("starfish")
        assert health["ready"] is True
        assert "cnef" not in health["binaries"] and "blastn" not in health["binaries"]


def test_check_tool_health_mibig_blast_requires_diamond(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    dmnd = tmp_path / "proteins.dmnd"
    clusters = tmp_path / "clusters.txt"
    dmnd.touch()
    clusters.touch()

    def which_blastp_only(binary: str) -> str | None:
        return "/bin/blastp" if binary == "blastp" else None

    with (
        patch(
            "funsuite_bgc_np.mibig_blast.find_mibig_database",
            return_value=(dmnd, None, clusters),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", side_effect=which_blastp_only),
    ):
        health = check_tool_health("mibig_blast")
        assert health["ready"] is False
        assert health["binaries"] == {"diamond": False, "blastp": True}
        assert any("'diamond'" in err for err in health["errors"])

    with (
        patch(
            "funsuite_bgc_np.mibig_blast.find_mibig_database",
            return_value=(dmnd, None, clusters),
        ),
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/bin/tool"),
    ):
        health = check_tool_health("mibig_blast")
        assert health["ready"] is True


def test_check_tool_health_stachelhaus_nn_requires_valid_reference_table(tmp_path: Path) -> None:
    """The ``stachelhaus_nn`` id is the FunSuite matcher: its only asset is the bundled table.

    (``maspr`` is the upstream predictor since T37; see tests/test_maspr.py.)
    """
    from funsuite_bgc_np.setup_tools import STACHELHAUS_REFERENCE_TSV, check_tool_health

    health = check_tool_health("stachelhaus_nn")
    assert health["ready"] is True
    assert health["assets"] == {"reference_tsv": True}
    assert health["packages"] == {}  # no torch / fair-esm / weights are required

    header = "\t".join(f"c{i}" for i in range(19)) + "\tsubstrate\tstachelhaus_code\n"
    row = "\t".join(["x"] * 19) + "\tPhe\tDGWTGAILSK\n"

    with patch("funsuite_bgc_np.setup_tools.STACHELHAUS_REFERENCE_TSV", tmp_path / "missing.tsv"):
        health = check_tool_health("stachelhaus_nn")
        assert health["ready"] is False
        assert health["assets"] == {"reference_tsv": False}
        assert "reference table" in health["errors"][0]
        assert "not found" in health["errors"][0]

    truncated = tmp_path / "truncated.tsv"
    truncated.write_text(header + row + "PLSAVPILSESERQQ\n", encoding="utf-8")
    with patch("funsuite_bgc_np.setup_tools.STACHELHAUS_REFERENCE_TSV", truncated):
        health = check_tool_health("stachelhaus_nn")
        assert health["ready"] is False
        assert "line 3 has 1 fields; expected 21" in health["errors"][0]

    valid = tmp_path / "valid.tsv"
    valid.write_text(header + row, encoding="utf-8")
    with patch("funsuite_bgc_np.setup_tools.STACHELHAUS_REFERENCE_TSV", valid):
        assert check_tool_health("stachelhaus_nn")["ready"] is True

    assert STACHELHAUS_REFERENCE_TSV.name == "adomain_reference_data.tsv"


def test_check_tool_health_raichu_requires_packages() -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    with patch("funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None):
        health = check_tool_health("raichu")
        assert health["ready"] is False
        assert set(health["packages"]) == {"raichu", "pikachu-chem", "timeout-decorator"}

    with patch(
        "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=MagicMock()
    ):
        assert check_tool_health("raichu")["ready"] is True


def test_check_tool_health_unknown_tool_is_not_ready() -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    health = check_tool_health("no-such-tool")
    assert health["ready"] is False
    assert "Unknown tool" in health["errors"][0]


def test_npclassifier_is_a_known_step3_tool_with_a_local_only_gate(tmp_path) -> None:
    """The REST adapter is gated on its settings (URL, writable cache), never on the network."""
    from funsuite_bgc_np.npclassifier import (
        NPClassifierConfig,
        check_npclassifier_health,
    )
    from funsuite_bgc_np.setup_tools import (
        KNOWN_TOOLS,
        check_tool_health,
        required_tools_for_step,
    )

    assert "npclassifier" in KNOWN_TOOLS
    assert required_tools_for_step(3) == ["bgc_mac_map", "npclassifier", "classyfire"]
    assert required_tools_for_step(3, skip_bgc_mac=True) == ["npclassifier", "classyfire"]
    assert required_tools_for_step(3, skip_npclassifier=True) == ["bgc_mac_map", "classyfire"]
    assert required_tools_for_step(3, skip_bgc_mac=True, skip_npclassifier=True) == ["classyfire"]
    assert required_tools_for_step(3, skip_bgc_mac=True, skip_npclassifier=True, skip_classyfire=True) == []

    with patch("funsuite_bgc_np.npclassifier.urllib_transport", side_effect=AssertionError("no network in pre-flight")):
        ok = check_tool_health("npclassifier")
        assert ok["ready"] is True
        assert ok["assets"] == {"endpoint": True, "cache_dir": True}
        bad_url = check_npclassifier_health(NPClassifierConfig(endpoint="ftp://nowhere", cache_dir=tmp_path))
        assert bad_url["ready"] is False
        assert "npclassifier.endpoint" in bad_url["errors"][0]
        blocker = tmp_path / "not-a-dir"
        blocker.write_text("x")
        bad_cache = check_npclassifier_health(NPClassifierConfig(cache_dir=blocker / "cache"))
        assert bad_cache["ready"] is False
        assert "cache directory" in bad_cache["errors"][0]


def test_classyfire_is_a_known_step3_tool_with_a_local_only_gate(tmp_path) -> None:
    """The ClassyFire adapter is gated on rdkit, the host URLs and a writable cache, never on the network."""
    pytest.importorskip("rdkit")
    from funsuite_bgc_np.classyfire import ClassyFireConfig, check_classyfire_health
    from funsuite_bgc_np.setup_tools import (
        KNOWN_TOOLS,
        bootstrap_tool,
        check_tool_health,
    )

    assert "classyfire" in KNOWN_TOOLS
    with patch("funsuite_bgc_np.classyfire.urllib_transport", side_effect=AssertionError("no network in pre-flight")):
        ok = check_tool_health("classyfire")
        assert ok["ready"] is True, ok["errors"]
        assert ok["packages"] == {"rdkit": True}
        assert ok["assets"] == {"mirror": True, "endpoint": True, "cache_dir": True}
        bad_url = check_classyfire_health(ClassyFireConfig(endpoint="ftp://nowhere", cache_dir=tmp_path))
        assert bad_url["ready"] is False
        assert "classyfire.endpoint" in bad_url["errors"][0]
        no_mirror = check_classyfire_health(ClassyFireConfig(mirror="", cache_dir=tmp_path))
        assert no_mirror["ready"] is True and no_mirror["assets"]["mirror"] is None
        blocker = tmp_path / "not-a-dir"
        blocker.write_text("x")
        bad_cache = check_classyfire_health(ClassyFireConfig(cache_dir=blocker / "cache"))
        assert bad_cache["ready"] is False
        assert "cache directory" in bad_cache["errors"][0]
        with patch("funsuite_bgc_np.classyfire.importlib.util.find_spec", return_value=None):
            no_rdkit = check_classyfire_health(ClassyFireConfig(cache_dir=tmp_path))
        assert no_rdkit["ready"] is False and no_rdkit["packages"] == {"rdkit": False}
        assert "rdkit" in no_rdkit["errors"][0]

    # Setup probes reachability once (network allowed at installation); nothing is downloaded.
    probe_calls: list[str] = []

    def fake_probe(config=None, *, transport=None, timeout_s=15.0):
        probe_calls.append("probe")
        return {"https://cfb.fiehnlab.ucdavis.edu": {"reachable": False, "status": None, "message": "unreachable: offline"}}

    with patch("funsuite_bgc_np.classyfire.check_classyfire_reachability", side_effect=fake_probe):
        assert bootstrap_tool("classyfire") is True
    assert probe_calls == ["probe"]


def test_pipeline_step_names_are_known_and_checkable() -> None:
    from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, check_tool_health

    for name in ("structure", "classify", "bioactivity", "consolidate", "maspr", "stachelhaus_nn"):
        assert name in KNOWN_TOOLS

    with patch(
        "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None
    ):
        bio = check_tool_health("bioactivity")
        assert bio["ready"] is False
        assert bio["packages"] == {"pikachu-chem": False}
        cons = check_tool_health("consolidate")
        assert cons["ready"] is False
        assert set(cons["packages"]) == {"biopython", "pydantic"}

    with patch(
        "funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=MagicMock()
    ):
        assert check_tool_health("bioactivity")["ready"] is True
        assert check_tool_health("consolidate")["ready"] is True


def test_composite_step_health_fails_when_any_component_fails() -> None:
    from funsuite_bgc_np.setup_tools import _composite_health

    def fake_health(name: str) -> dict:
        ready = name != "maspr"
        return {
            "name": name,
            "ready": ready,
            "binaries": {},
            "packages": {name: True},
            "assets": {},
            "errors": [] if ready else ["reference table missing"],
        }

    with patch("funsuite_bgc_np.setup_tools.check_tool_health", side_effect=fake_health):
        health = _composite_health("structure", ["maspr", "raichu", "bgc_mac_map"])
        assert health["ready"] is False
        assert health["components"] == {"maspr": False, "raichu": True, "bgc_mac_map": True}
        assert health["errors"] == ["[maspr] reference table missing"]
        assert set(health["packages"]) == {"maspr", "raichu", "bgc_mac_map"}

        health = _composite_health("classify", ["bgc_mac_map"])
        assert health["ready"] is True


def test_required_tools_for_step() -> None:
    from funsuite_bgc_np.setup_tools import required_tools_for_step

    assert required_tools_for_step(2) == ["stachelhaus_nn", "raichu", "bgc_mac_map"]
    # MASPR alone: no RAIChU, hence no SMILES for BGC-MAP (T37)
    assert required_tools_for_step(2, engine="maspr") == ["maspr"]
    assert required_tools_for_step(2, engine="maspr", skip_raichu=True) == ["maspr"]
    assert required_tools_for_step(2, engine="raichu") == ["raichu", "bgc_mac_map"]
    assert required_tools_for_step(2, engine="antismash", skip_bgc_map=True) == []
    assert required_tools_for_step(2, skip_raichu=True, skip_bgc_map=True) == ["stachelhaus_nn"]
    assert required_tools_for_step(3) == ["bgc_mac_map", "npclassifier", "classyfire"]
    assert required_tools_for_step(3, skip_bgc_mac=True) == ["npclassifier", "classyfire"]
    assert required_tools_for_step(3, skip_bgc_mac=True, skip_npclassifier=True) == ["classyfire"]
    assert required_tools_for_step(3, skip_bgc_mac=True, skip_npclassifier=True, skip_classyfire=True) == []
    assert required_tools_for_step(4) == ["bioactivity", "admet_ai"]
    assert required_tools_for_step(4, skip_admet_ai=True) == ["bioactivity"]
    with pytest.raises(ValueError):
        required_tools_for_step(1)


def test_bootstrap_tool_has_explicit_branches_and_no_fallthrough() -> None:
    from funsuite_bgc_np.setup_tools import bootstrap_tool

    with patch("funsuite_bgc_np.setup_tools.bootstrap_maspr") as mock_maspr:
        assert bootstrap_tool("maspr") is True
        mock_maspr.assert_called_once_with(reporter=None)

    with patch("funsuite_bgc_np.setup_tools.bootstrap_stachelhaus_nn") as mock_nn:
        assert bootstrap_tool("stachelhaus_nn") is True
        mock_nn.assert_called_once_with(reporter=None)

    with patch("funsuite_bgc_np.setup_tools.bootstrap_raichu") as mock_raichu:
        assert bootstrap_tool("raichu") is True
        mock_raichu.assert_called_once_with(reporter=None)

    with (
        patch("funsuite_bgc_np.setup_tools.bootstrap_maspr") as mock_maspr,
        patch("funsuite_bgc_np.setup_tools.bootstrap_stachelhaus_nn") as mock_nn,
        patch("funsuite_bgc_np.setup_tools.bootstrap_raichu") as mock_raichu,
        patch("funsuite_bgc_np.bgc_mac_map.bootstrap_bgc_annotation") as mock_mac,
    ):
        assert bootstrap_tool("structure") is True
        mock_nn.assert_called_once()
        mock_raichu.assert_called_once()
        mock_mac.assert_called_once()
        mock_maspr.assert_not_called()  # the ensemble engine never needs the MASPR server

    with pytest.raises(ValueError, match="Cannot bootstrap unknown tool 'no-such-tool'"):
        bootstrap_tool("no-such-tool")


def test_bootstrap_stachelhaus_nn_validates_bundled_table_and_downloads_nothing(tmp_path: Path) -> None:
    from funsuite_bgc_np.setup_tools import (
        STACHELHAUS_REFERENCE_TSV,
        bootstrap_stachelhaus_nn,
    )

    reporter = MagicMock()
    assert bootstrap_stachelhaus_nn(reporter=reporter) == STACHELHAUS_REFERENCE_TSV
    reporter.initialization.assert_called_once()
    assert "891 records" in reporter.initialization.call_args.args[0]

    truncated = tmp_path / "truncated.tsv"
    header = "\t".join(f"c{i}" for i in range(19)) + "\tsubstrate\tstachelhaus_code\n"
    truncated.write_text(header + "short\n", encoding="utf-8")
    with (
        patch("funsuite_bgc_np.setup_tools.STACHELHAUS_REFERENCE_TSV", truncated),
        pytest.raises(ValueError, match="line 2 has 1 fields; expected 21"),
    ):
        bootstrap_stachelhaus_nn()


def test_register_step1_tools_records_import_failures() -> None:
    from funsuite_bgc_np import mining

    real_import = mining.importlib.import_module

    def failing_import(name: str, package: str | None = None):
        if name == ".cassis":
            raise ImportError("No module named 'pyhmmer'")
        return real_import(name, package=package)

    try:
        with patch.object(mining.importlib, "import_module", side_effect=failing_import):
            unavailable = mining.register_step1_tools()
        assert unavailable == {"cassis": "ImportError: No module named 'pyhmmer'"}
        assert mining.TOOL_UNAVAILABLE == unavailable
        # A later successful import clears the recorded status
        assert mining.register_step1_tools() == {}
    finally:
        mining.TOOL_UNAVAILABLE.clear()


def test_discover_bgcs_refuses_unavailable_tools(tmp_path: Path) -> None:
    sample = tmp_path / "sample_01"
    sample.mkdir()
    (sample / "sample.gbk").touch()
    out_root = tmp_path / "results"

    with (
        patch(
            "funsuite_bgc_np.mining.register_step1_tools",
            return_value={"starfish": "ImportError: No module named 'pyhmmer'"},
        ),
        patch(
            "funsuite_bgc_np.mining.run_antismash",
            return_value=out_root / "sample_01" / "antismash",
        ) as mock_as,
    ):
        # tools="all" must not silently run a shorter list
        with pytest.raises(RuntimeError, match=r"tool_unavailable[\s\S]*starfish"):
            discover_bgcs([sample], output_dir=out_root, tools="all", consolidate=False)
        with pytest.raises(RuntimeError, match="starfish"):
            discover_bgcs([sample], output_dir=out_root, tools=["all"], consolidate=False)
        # An explicit request for the unavailable tool fails with the recorded reason
        with pytest.raises(RuntimeError, match="No module named 'pyhmmer'"):
            discover_bgcs([sample], output_dir=out_root, tools="antismash,starfish", consolidate=False)
        mock_as.assert_not_called()

        # Available tools still run
        res = discover_bgcs([sample], output_dir=out_root, tools="antismash", consolidate=False)
        assert res == [out_root / "sample_01" / "antismash"]
        mock_as.assert_called_once()


def test_ensure_tool_ready_rejects_missing_assets_at_initialization() -> None:
    from funsuite_bgc_np.setup_tools import ensure_tool_ready

    with (
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health",
            return_value={"name": "fbgm", "ready": False, "errors": ["Missing models"]},
        ),
        pytest.raises(
            RuntimeError,
            match="All downloads and configurations must occur during installation and NOT during initialization",
        ),
    ):
        # auto_download=False (default for initialization)
        ensure_tool_ready("fbgm", auto_download=False)


def test_ensure_tool_ready_bootstraps_during_installation() -> None:
    from funsuite_bgc_np.setup_tools import ensure_tool_ready

    # First check: not ready; second check after bootstrap: ready
    with (
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health",
            side_effect=[
                {"name": "corefinder", "ready": False, "errors": ["Missing model"]},
                {"name": "corefinder", "ready": True, "errors": []},
            ],
        ),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool") as mock_boot,
    ):
        ensure_tool_ready("corefinder", auto_download=True)
        mock_boot.assert_called_once_with("corefinder", reporter=None)


def test_setup_all_tools_check_only() -> None:
    from funsuite_bgc_np.setup_tools import setup_all_tools

    with (
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health",
            return_value={"name": "test", "ready": True, "packages": {}, "errors": []},
        ),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool") as mock_boot,
    ):
        setup_all_tools(check_only=True)
        mock_boot.assert_not_called()


def test_setup_all_tools_runs_all_bootstraps() -> None:
    from funsuite_bgc_np.setup_tools import setup_all_tools

    with (
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health",
            return_value={"name": "test", "ready": True, "packages": {}, "errors": []},
        ),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool") as mock_boot,
    ):
        setup_all_tools(check_only=False)
        assert (
            mock_boot.call_count == 18
        )  # antismash, corefinder, fbgm, funbgcex, icsbgc, toucan, cassis, smips, starfish, bigscape, mibig_blast, stachelhaus_nn, maspr, raichu, bgc_mac_map, npclassifier, classyfire, admet_ai


def _health(name: str, **overrides: object) -> dict:
    status = {
        "name": name,
        "ready": True,
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [],
    }
    status.update(overrides)
    return status


def test_setup_all_tools_never_pip_installs_and_defers_dedicated_env_packages(capsys) -> None:
    """T05: packages missing from the root env for a dedicated-env tool are reported with
    the env that provides them; nothing is installed and setup does not abort."""
    from funsuite_bgc_np.setup_tools import setup_all_tools

    def health(name: str) -> dict:
        if name == "raichu":
            return _health(
                name,
                ready=False,
                packages={"raichu": False},
                errors=["Missing Python package: raichu"],
            )
        return _health(name)

    with (
        patch("funsuite_bgc_np.setup_tools.check_tool_health", side_effect=health),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool"),
        patch("subprocess.run") as run,
    ):
        setup_all_tools(check_only=False)

    run.assert_not_called()
    out = capsys.readouterr().out
    assert "workflow/envs/raichu.yaml" in out
    assert "conda run -n funsuite-raichu funsuite setup --check-only" in out
    assert "except: raichu" in out


def test_setup_all_tools_still_aborts_on_missing_assets_of_dedicated_env_tools() -> None:
    from funsuite_bgc_np.setup_tools import setup_all_tools

    def health(name: str) -> dict:
        if name == "corefinder":
            return _health(
                name,
                ready=False,
                packages={"transformers": False},
                assets={"model": False},
                errors=["CoreFinder model weights missing"],
            )
        return _health(name)

    with (
        patch("funsuite_bgc_np.setup_tools.check_tool_health", side_effect=health),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool"),
        pytest.raises(RuntimeError, match="corefinder"),
    ):
        setup_all_tools(check_only=False)


def _smips_health(**missing: bool) -> dict:
    """``check_tool_health('smips')`` with every key present except those passed as False."""
    binaries = {"perl": True, "nextflow": True}
    assets = {
        "models_and_databases": True,
        "perl_modules": True,
        "smips_pl_compiles": True,
        "interproscan_pipeline": True,
        "interproscan_data": True,
        "interproscan_containers": True,
    }
    for key, present in missing.items():
        (binaries if key in binaries else assets)[key] = present
    ready = all(binaries.values()) and all(assets.values())
    errors = [] if ready else [f"{key} missing" for key, present in missing.items() if not present]
    return _health("smips", ready=ready, binaries=binaries, assets=assets, errors=errors)


def _setup_with_smips(smips_health: dict, *, engine: str | None):
    from funsuite_bgc_np.setup_tools import setup_all_tools

    def health(name: str) -> dict:
        return smips_health if name == "smips" else _health(name)

    with (
        patch("funsuite_bgc_np.setup_tools.check_tool_health", side_effect=health),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool"),
        patch("funsuite_bgc_np.setup_tools.detect_container_engine", return_value=engine),
    ):
        setup_all_tools(check_only=False)


def test_setup_all_tools_defers_the_smips_rule_env_runtime(capsys) -> None:
    """T34/T80: perl, its modules, the perl -c check and Nextflow come from
    workflow/envs/smips.yaml; missing from the setup environment, they are deferred to that
    env, not an abort."""
    _setup_with_smips(_smips_health(perl_modules=False, nextflow=False), engine="docker")
    out = capsys.readouterr().out
    assert "workflow/envs/smips.yaml" in out and "perl and Nextflow" in out
    assert "conda run -n funsuite-smips funsuite setup --check-only" in out
    assert "except: smips" in out
    assert "container engine" not in out


def test_setup_all_tools_reports_interproscan_without_a_container_engine(capsys) -> None:
    _setup_with_smips(
        _smips_health(interproscan_pipeline=False, perl_modules=False), engine=None
    )
    out = capsys.readouterr().out
    assert "InterProScan 6 needs a container engine" in out and "except: smips" in out
    assert "conda run -n funsuite-smips funsuite setup --check-only" in out


def test_setup_all_tools_aborts_when_interproscan_is_incomplete_with_an_engine() -> None:
    for missing in ("interproscan_pipeline", "interproscan_data", "interproscan_containers"):
        with pytest.raises(RuntimeError, match="smips"):
            _setup_with_smips(_smips_health(**{missing: False}), engine="docker")


def test_setup_all_tools_aborts_when_the_smips_clone_is_missing_anywhere() -> None:
    with pytest.raises(RuntimeError, match="smips"):
        _setup_with_smips(
            _smips_health(models_and_databases=False, interproscan_pipeline=False), engine=None
        )


def test_setup_check_only_prints_the_smips_block(capsys) -> None:
    from funsuite_bgc_np.setup_tools import setup_all_tools

    smips = _smips_health(interproscan_pipeline=False, nextflow=False)

    def health(name: str) -> dict:
        return smips if name == "smips" else _health(name)

    with (
        patch("funsuite_bgc_np.setup_tools.check_tool_health", side_effect=health),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool") as boot,
    ):
        setup_all_tools(check_only=True)
    boot.assert_not_called()
    out = capsys.readouterr().out
    block = out.split("[Tool: smips]")[1].split("[Tool:")[0]
    assert "✗ smips: NOT ready" in block
    assert "interproscan_pipeline missing" in block and "nextflow missing" in block
    assert "conda env 'funsuite-smips'" in block


def test_bootstrap_tool_smips_clones_smips_pl_then_installs_interproscan() -> None:
    from funsuite_bgc_np.setup_tools import bootstrap_tool

    order: list[str] = []
    with (
        patch(
            "funsuite_bgc_np.setup_tools.bootstrap_cassis",
            side_effect=lambda **_: order.append("clone"),
        ),
        patch(
            "funsuite_bgc_np.setup_tools.bootstrap_interproscan",
            side_effect=lambda **_: order.append("interproscan"),
        ),
    ):
        assert bootstrap_tool("smips") is True
        assert order == ["clone", "interproscan"]
        order.clear()
        assert bootstrap_tool("cassis") is True
        assert order == ["clone"]  # CASSIS never downloads InterProScan


def test_bootstrap_tool_icsbgc_also_clones_cassis() -> None:
    """T36: icsbgc's health requires the cassis.pl clone, and setup_all_tools reaches icsbgc
    before cassis, so a fresh install must clone it at the icsbgc step."""
    from funsuite_bgc_np.setup_tools import bootstrap_tool

    with (
        patch("funsuite_bgc_np.setup_tools.bootstrap_icsbgc") as ics,
        patch("funsuite_bgc_np.setup_tools.bootstrap_cassis") as clone,
    ):
        assert bootstrap_tool("icsbgc") is True
    ics.assert_called_once()
    clone.assert_called_once()


def _cassis_stack_health(name: str, **missing: bool) -> dict:
    """``check_tool_health`` of a cassis.pl tool with every key present except those passed."""
    binaries = {"perl": True, "meme": True, "fimo": True}
    assets = {"models_and_databases": True, "perl_modules": True}
    for key, present in missing.items():
        (binaries if key in binaries else assets)[key] = present
    ready = all(binaries.values()) and all(assets.values())
    errors = [] if ready else [f"{key} missing" for key, present in missing.items() if not present]
    return _health(name, ready=ready, binaries=binaries, assets=assets, errors=errors)


def test_setup_all_tools_defers_the_cassis_pl_runtime_of_icsbgc_and_cassis(capsys) -> None:
    """The reported bug: in the root env the cassis.pl modules (icsbgc.yaml / cassis.yaml) and
    MEME 4.12.0 (the funsuite-meme helper env) are absent by design; setup defers them to
    those envs instead of aborting, and never probes a container engine for them."""
    from funsuite_bgc_np.setup_tools import setup_all_tools

    gaps = {"perl_modules": False, "meme": False, "fimo": False}

    def health(name: str) -> dict:
        if name in ("icsbgc", "cassis"):
            return _cassis_stack_health(name, **gaps)
        return _health(name)

    with (
        patch("funsuite_bgc_np.setup_tools.check_tool_health", side_effect=health),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool"),
        patch("funsuite_bgc_np.setup_tools.detect_container_engine") as engine,
    ):
        setup_all_tools(check_only=False)

    engine.assert_not_called()
    out = capsys.readouterr().out
    for tool in ("icsbgc", "cassis"):
        block = out.split(f"[Tool: {tool}]")[1].split("[Tool:")[0]
        assert f"workflow/envs/{tool}.yaml" in block and "cassis.pl modules" in block
        assert "workflow/envs/meme.yaml" in block and "FUNSUITE_MEME_DIR" in block
        assert f"conda run -n funsuite-{tool} funsuite setup --check-only" in block
    assert "except: icsbgc, cassis" in out


def test_setup_all_tools_still_aborts_when_the_cassis_clone_or_icsbgc_assets_are_missing() -> None:
    from funsuite_bgc_np.setup_tools import setup_all_tools

    for tool, key in (
        ("icsbgc", "models_and_databases"),
        ("icsbgc", "databases"),
        ("cassis", "models_and_databases"),
    ):
        broken = _cassis_stack_health(tool, **{key: False, "perl_modules": False})

        def health(name: str, tool: str = tool, broken: dict = broken) -> dict:
            return broken if name == tool else _health(name)

        with (
            patch("funsuite_bgc_np.setup_tools.check_tool_health", side_effect=health),
            patch("funsuite_bgc_np.setup_tools.bootstrap_tool"),
            pytest.raises(RuntimeError, match=tool),
        ):
            setup_all_tools(check_only=False)


def test_missing_package_errors_name_the_environment_that_provides_them() -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    with patch("funsuite_bgc_np.setup_tools.importlib.util.find_spec", return_value=None):
        raichu = check_tool_health("raichu")
        bioactivity = check_tool_health("bioactivity")

    assert raichu["ready"] is False
    assert any("workflow/envs/raichu.yaml" in err for err in raichu["errors"])
    assert bioactivity["ready"] is False
    assert any("environment.yml" in err for err in bioactivity["errors"])


def test_no_pip_install_code_path_remains() -> None:
    """T05: no module pip-installs anything (setup or run time) or tells the user to."""
    import funsuite_bgc_np

    package_dir = Path(funsuite_bgc_np.__file__).parent
    for source_file in sorted(package_dir.rglob("*.py")):
        source = source_file.read_text(encoding="utf-8")
        assert '"-m", "pip"' not in source, source_file.name  # subprocess argv form
        assert '"pip", "install"' not in source, source_file.name
        assert "pip install" not in source, source_file.name  # user-facing hints


def test_preflight_check_tools_verifies_enabled() -> None:
    from funsuite_bgc_np.setup_tools import preflight_check_tools

    with patch("funsuite_bgc_np.setup_tools.ensure_tool_ready") as mock_ensure:
        preflight_check_tools(
            tools={
                "step1": [
                    "antismash",
                    "fbgm",
                    "funbgcex",
                    "icsbgc",
                    "toucan",
                    "cassis",
                    "smips",
                ]
            },
            auto_download=False,
        )
        assert mock_ensure.call_count == 7
        mock_ensure.assert_any_call("antismash", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("fbgm", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("funbgcex", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("icsbgc", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("toucan", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("cassis", reporter=None, auto_download=False)
        mock_ensure.assert_any_call("smips", reporter=None, auto_download=False)

    # Pipeline step names (config/config.yaml defaults) are verified, not skipped
    with patch("funsuite_bgc_np.setup_tools.ensure_tool_ready") as mock_ensure:
        preflight_check_tools(
            tools={
                "step1": ["antismash", "consolidate"],
                "step2": ["structure"],
                "step3": ["classify"],
                "step4": ["bioactivity"],
            },
            auto_download=False,
        )
        assert mock_ensure.call_count == 5
        for name in ("consolidate", "structure", "classify", "bioactivity"):
            mock_ensure.assert_any_call(name, reporter=None, auto_download=False)

    # An unknown name is a configuration error, not a silent skip
    with (
        patch("funsuite_bgc_np.setup_tools.ensure_tool_ready") as mock_ensure,
        pytest.raises(RuntimeError, match="Unknown tool name.*typo_tool"),
    ):
        preflight_check_tools(tools={"step1": ["antismash", "typo_tool"]})
    mock_ensure.assert_not_called()


def test_cli_setup_command(tmp_path: Path) -> None:
    from funsuite_bgc_np.cli import main

    with patch("funsuite_bgc_np.cli.setup_all_tools") as mock_setup:
        ret = main(["setup", "--check-only", "--log-dir", str(tmp_path)])
        assert ret == 0
        mock_setup.assert_called_once()


def test_all_step1_tools_implement_is_complete(tmp_path: Path) -> None:
    """Verify that all Step 1 tools implement the is_complete method."""
    import importlib

    from funsuite_bgc_np.base import STEP_TOOL_ORDER, registry

    for mod in (
        "funsuite_bgc_np.mining",
        "funsuite_bgc_np.corefinder",
        "funsuite_bgc_np.fbgm",
        "funsuite_bgc_np.toucan",
        "funsuite_bgc_np.funbgcex",
        "funsuite_bgc_np.cassis",
        "funsuite_bgc_np.icsbgc",
        "funsuite_bgc_np.starfish",
    ):
        importlib.import_module(mod)

    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()

    for tool_name in STEP_TOOL_ORDER[1]:
        tool = registry.get(tool_name)
        assert hasattr(tool, "is_complete"), f"Tool {tool_name} must have an is_complete method"
        assert callable(tool.is_complete), f"Tool {tool_name}.is_complete must be callable"
        # On an empty directory, is_complete should return False
        assert tool.is_complete(empty_dir) is False
