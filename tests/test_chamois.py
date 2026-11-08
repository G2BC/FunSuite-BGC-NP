"""Tests of the CHAMOIS wrapper (T51) and of its place in Chemical Classification.

The unit tests read the real CHAMOIS 0.2.2 output in ``tests/fixtures/chamois/`` (two real
antiSMASH regions, see its README) and run the wrapper against a fake ``funsuite-chamois``
environment whose ``chamois`` and ``python`` hand back that output. The integration tests need
a real CHAMOIS environment (``FUNSUITE_CHAMOIS_ENV``) and rerun the upstream command.
"""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import pytest
from Bio import SeqIO

from funsuite_bgc_np import chamois as chamois_mod
from funsuite_bgc_np.chamois import (
    CHAMOIS_ENV_VAR,
    MIN_PROBABILITY,
    POSITIVE_THRESHOLD,
    ChamoisError,
    ChamoisInput,
    ChamoisUnavailableError,
    chamois_binary_path,
    chamois_predict_command,
    check_chamois_health,
    parse_chamois_export,
    read_genbank_records,
    record_input_problem,
    run_chamois_payload,
    run_chamois_predict,
    stage_chamois_input,
)
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.defaults import TOOL_DEFAULTS, available_cpus
from funsuite_bgc_np.consolidation.models import (
    METHOD_NOT_COMPUTED,
    ChemicalClassification,
    ConsolidatedBGC,
    MobilomeContext,
    ToolEvidence,
)
from funsuite_bgc_np.setup_tools import check_tool_health, required_tools_for_step
from funsuite_bgc_np.chemical_classification import (
    BGC_MAC_NO_ANTISMASH_REGION_REASON,
    BGC_MAC_NO_ANTISMASH_REGION_SAMPLE_REASON,
    CHAMOIS_NO_ANTISMASH_REGION_REASON,
    CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON,
    ChemicalClassifier,
)

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE_DIR = FIXTURES / "chamois"
EXPORT = FIXTURE_DIR / "chamois_predictions.json"
HDF5 = FIXTURE_DIR / "chamois_predictions.hdf5"
RESULTS = FIXTURE_DIR / "chamois_results.json"
GLIOTOXIN = FIXTURES / "antismash" / "NC_007199.1.region001.gbk"
TERPENE = FIXTURES / "bgc_mac" / "KV441386.1.region001.gbk"
METHOD = "upstream:chamois@0.2.2"

#: Stands in for the funsuite-chamois interpreter: the module, version and location probes of
#: tool_envs.py, and the AnnData export (which hands back $FAKE_CHAMOIS_EXPORT).
FAKE_PYTHON = """#!/bin/sh
if [ "$1" = "-I" ]; then
  cp "$FAKE_CHAMOIS_EXPORT" "$5"
  exit 0
fi
case "$2" in
  *spec.origin*) echo "$FAKE_CHAMOIS_PKG/__init__.py" ;;
  *importlib.metadata.version*) echo "0.2.2" ;;
  *json.dumps*) echo '{"chamois": true, "anndata": true, "h5py": true, "pyhmmer": true, "gb_io": true}' ;;
esac
"""
#: Stands in for `chamois`: records its arguments and writes $FAKE_CHAMOIS_HDF5 as the output.
FAKE_CHAMOIS = """#!/bin/sh
echo "$@" > "$FAKE_CHAMOIS_ARGS"
out=""
prev=""
for arg in "$@"; do
  if [ "$prev" = "--output" ]; then out="$arg"; fi
  prev="$arg"
done
exit_code="${FAKE_CHAMOIS_EXIT:-0}"
if [ "$exit_code" != "0" ]; then echo "chamois failed" >&2; exit "$exit_code"; fi
cp "$FAKE_CHAMOIS_HDF5" "$out"
"""


def _export(names: list[str] | None = None) -> dict:
    data = json.loads(EXPORT.read_text(encoding="utf-8"))
    if names is not None:
        for obs, name in zip(data["observations"], names, strict=True):
            obs["name"] = name
    return data


@pytest.fixture
def fake_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A funsuite-chamois stand-in named by FUNSUITE_CHAMOIS_ENV; returns a setter of the export."""
    prefix = tmp_path / "funsuite-chamois"
    bin_dir = prefix / "bin"
    bin_dir.mkdir(parents=True)
    for name, body in (("python", FAKE_PYTHON), ("chamois", FAKE_CHAMOIS)):
        (bin_dir / name).write_text(body, encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    package = tmp_path / "site-packages" / "chamois"
    (package / "predictor").mkdir(parents=True)
    (package / "domains").mkdir()
    (package / "predictor" / "predictor.json").write_text("{}", encoding="utf-8")
    (package / "domains" / "Pfam38.0.hmm.zst").write_bytes(b"")
    monkeypatch.setenv(CHAMOIS_ENV_VAR, str(prefix))
    monkeypatch.setenv("FAKE_CHAMOIS_PKG", str(package))
    monkeypatch.setenv("FAKE_CHAMOIS_HDF5", str(HDF5))
    monkeypatch.setenv("FAKE_CHAMOIS_ARGS", str(tmp_path / "chamois-args.txt"))

    def export_with(names: list[str] | None = None) -> Path:
        path = tmp_path / "export.json"
        path.write_text(json.dumps(_export(names)), encoding="utf-8")
        monkeypatch.setenv("FAKE_CHAMOIS_EXPORT", str(path))
        return path

    export_with()
    return {"prefix": prefix, "package": package, "args": tmp_path / "chamois-args.txt", "export_with": export_with}


def _inputs() -> list[ChamoisInput]:
    return [
        ChamoisInput(key=f"rec{n:05d}", genbank_file=path, record=read_genbank_records(path)[0])
        for n, path in enumerate((GLIOTOXIN, TERPENE), start=1)
    ]


# ---------------------------------------------------------------------------------------------
# The upstream output: parser bound to the real 0.2.2 fixture
# ---------------------------------------------------------------------------------------------


class TestParseChamoisExport:
    def test_real_output_gives_the_classes_at_the_floor(self) -> None:
        version, observations = parse_chamois_export(_export())
        assert version == "0.2.2"
        assert list(observations) == ["rec00001", "rec00002"]
        gliotoxin, terpene = observations["rec00001"], observations["rec00002"]
        assert (gliotoxin["genes"], gliotoxin["length"]) == (32, 100505)
        assert (terpene["genes"], terpene["length"]) == (8, 31585)
        # `ic` is upstream's own, over its p > 0.5 call: the floor does not touch it.
        assert gliotoxin["ic"] == pytest.approx(2.9130323135919003)
        assert terpene["ic"] == pytest.approx(0.9954653164624875)
        # 12 and 8 classes are above upstream's 0.5 call; 5 and 3 of them are at the floor of 0.9.
        assert len(gliotoxin["classes"]) == 5 and len(terpene["classes"]) == 3
        by_id = {c.chemont_id: c for c in gliotoxin["classes"]}
        assert by_id["CHEMONTID:0000323"].name == "Organooxygen compounds"
        assert by_id["CHEMONTID:0000323"].probability == pytest.approx(0.9789276732874383)
        assert "CHEMONTID:0000265" not in by_id  # Carboxylic acids and derivatives, 0.813: upstream's call, under the floor
        # Every class at the floor, and only those, in the model's order.
        raw = _export()
        ids = [c["id"] for c in raw["classes"]]
        for name, row in zip(("rec00001", "rec00002"), raw["probabilities"], strict=True):
            expected = [ids[j] for j, p in enumerate(row) if p >= MIN_PROBABILITY]
            assert [c.chemont_id for c in observations[name]["classes"]] == expected
            assert all(c.probability >= MIN_PROBABILITY for c in observations[name]["classes"])
        assert len(ids) == 539

    def test_the_floor_is_one_constant_above_upstreams_call(self) -> None:
        assert MIN_PROBABILITY == TOOL_DEFAULTS["chamois"]["min_probability"] == 0.9
        assert MIN_PROBABILITY > POSITIVE_THRESHOLD == 0.5

    def test_upstreams_own_call_is_still_readable_by_naming_it(self) -> None:
        _version, observations = parse_chamois_export(_export(), POSITIVE_THRESHOLD)
        assert len(observations["rec00001"]["classes"]) == 12 and len(observations["rec00002"]["classes"]) == 8

    def test_the_payload_fixture_matches_the_parser(self) -> None:
        payload = json.loads(RESULTS.read_text(encoding="utf-8"))
        _version, observations = parse_chamois_export(_export())
        assert payload["method"] == METHOD
        for result, name in zip(payload["results"], ("rec00001", "rec00002"), strict=True):
            assert [c["chemont_id"] for c in result["classes"]] == [
                c.chemont_id for c in observations[name]["classes"]
            ]
        assert [r["genbank_file"] for r in payload["results"]] == [GLIOTOXIN.name, TERPENE.name]
        assert [r["record_name"] for r in payload["results"]] == ["NC_007199", "KV441386"]

    def test_a_class_counts_at_the_floor_and_not_below_it(self) -> None:
        data = _export()
        n = len(data["classes"])
        data["probabilities"][0] = [MIN_PROBABILITY] + [0.8999] * (n - 1)
        _version, observations = parse_chamois_export(data)
        assert [c.chemont_id for c in observations["rec00001"]["classes"]] == [data["classes"][0]["id"]]
        data["probabilities"][0] = [0.8999] * n
        assert parse_chamois_export(data)[1]["rec00001"]["classes"] == []

    def test_a_class_at_upstreams_call_is_not_a_prediction(self) -> None:
        # upstream's call is strictly above 0.5: a floor named at 0.5 keeps nothing that is not above it
        data = _export()
        data["probabilities"][0] = [0.5] * len(data["classes"])
        assert parse_chamois_export(data, POSITIVE_THRESHOLD)[1]["rec00001"]["classes"] == []

    @pytest.mark.parametrize(
        "mutation",
        [
            lambda d: d.pop("uns"),
            lambda d: d.pop("classes"),
            lambda d: d["probabilities"].pop(),
            lambda d: d["probabilities"][0].pop(),
            lambda d: d["observations"][1].update(name="rec00001"),
            lambda d: d.update(classes=[]),
        ],
    )
    def test_an_output_off_the_verified_layout_is_refused(self, mutation) -> None:
        data = _export()
        mutation(data)
        with pytest.raises(ChamoisError):
            parse_chamois_export(data)


# ---------------------------------------------------------------------------------------------
# The input: region records, checked and staged under unique names
# ---------------------------------------------------------------------------------------------


class TestInput:
    def test_the_verified_command_line(self) -> None:
        assert chamois_predict_command(Path("in.gbk"), Path("out.hdf5"), binary="/env/bin/chamois") == [
            "/env/bin/chamois", "--no-color", "predict", "--cds", "--input", "in.gbk", "--output", "out.hdf5",
        ]
        # --jobs is a global option: it precedes the subcommand.
        cmd = chamois_predict_command(Path("in.gbk"), Path("out.hdf5"), jobs=3)
        assert cmd[:4] == ["chamois", "--no-color", "--jobs", "3"] and cmd[4] == "predict"

    def test_antismash_regions_are_accepted(self) -> None:
        for path in (GLIOTOXIN, TERPENE):
            records = read_genbank_records(path)
            assert len(records) == 1 and record_input_problem(records[0]) is None

    def test_a_record_without_cds_or_translation_is_refused(self) -> None:
        record = read_genbank_records(TERPENE)[0]
        record.features = [f for f in record.features if f.type != "CDS"]
        assert "no CDS feature" in record_input_problem(record)
        record = read_genbank_records(TERPENE)[0]
        cds = [f for f in record.features if f.type == "CDS"]
        del cds[0].qualifiers["translation"]
        problem = record_input_problem(record)
        assert "1 of 8 CDS features have no /translation" in problem and "ignoring exons" in problem

    def test_staging_renames_only_the_records(self, tmp_path: Path) -> None:
        # Two regions of one contig share its LOCUS name, which CHAMOIS indexes its rows by.
        first = read_genbank_records(TERPENE)[0]
        second = read_genbank_records(TERPENE)[0]
        inputs = [
            ChamoisInput(key="bgc00001", genbank_file=TERPENE, record=first),
            ChamoisInput(key="bgc00002", genbank_file=TERPENE, record=second),
        ]
        staged = stage_chamois_input(inputs, tmp_path / "in.gbk")
        written = list(SeqIO.parse(staged, "genbank"))
        assert [r.name for r in written] == ["bgc00001", "bgc00002"]
        assert first.name == "KV441386" and inputs[0].record_name == "KV441386"
        for record in written:
            assert str(record.seq) == str(first.seq)
            assert [f.qualifiers["translation"] for f in record.features if f.type == "CDS"] == [
                f.qualifiers["translation"] for f in first.features if f.type == "CDS"
            ]
        with pytest.raises(ValueError, match="unique"):
            stage_chamois_input([inputs[0], inputs[0]], tmp_path / "dup.gbk")


# ---------------------------------------------------------------------------------------------
# The run, against a stand-in of the funsuite-chamois environment
# ---------------------------------------------------------------------------------------------


class TestRun:
    def test_one_run_over_the_staged_records(self, fake_env, tmp_path: Path) -> None:
        run = run_chamois_predict(_inputs(), tmp_path / "work")
        args = fake_env["args"].read_text(encoding="utf-8").split()
        # --jobs is a global option (it precedes the subcommand); without a count it is every
        # available CPU (T100).
        assert args[:5] == ["--no-color", "--jobs", str(available_cpus()), "predict", "--cds"]
        assert (tmp_path / "work" / "chamois_input.gbk").is_file()
        assert [r.name for r in SeqIO.parse(tmp_path / "work" / "chamois_input.gbk", "genbank")] == [
            "rec00001", "rec00002",
        ]
        assert run.version == "0.2.2" and run.method == METHOD and not run.failures
        assert run.predictor == "3ea553ff2ad38bc1e1a0a8667cad0c41d5baacde5773115b67f587e61a23a0bc"
        gliotoxin = run.predictions["rec00001"]
        assert (gliotoxin.genbank_file, gliotoxin.record_name, gliotoxin.genes) == (GLIOTOXIN.name, "NC_007199", 32)
        assert gliotoxin.method == METHOD and gliotoxin.probability_threshold == MIN_PROBABILITY == 0.9
        assert len(gliotoxin.classes) == 5 and len(run.predictions["rec00002"].classes) == 3
        summary = run.summary()
        assert summary["probability_threshold"] == 0.9 and summary["upstream_threshold"] == 0.5
        assert summary["records_submitted"] == 2 and summary["records_predicted"] == 2
        assert summary["output_hdf5"].endswith("chamois_predictions.hdf5")

    def test_a_record_missing_from_the_output_is_reported(self, fake_env, tmp_path: Path) -> None:
        extra = ChamoisInput(key="rec00003", genbank_file=TERPENE, record=read_genbank_records(TERPENE)[0])
        run = run_chamois_predict([*_inputs(), extra], tmp_path / "work")
        assert run.failures == {"rec00003": "the CHAMOIS output has no row for this record"}
        assert set(run.predictions) == {"rec00001", "rec00002"}

    def test_a_failed_run_raises(self, fake_env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("FAKE_CHAMOIS_EXIT", "3")
        log = tmp_path / "chamois.log"
        with pytest.raises(ChamoisError, match="exited with code 3"):
            run_chamois_predict(_inputs(), tmp_path / "work", log_file=log)
        assert "chamois failed" in log.read_text(encoding="utf-8")

    def test_a_missing_environment_fails_loudly(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(CHAMOIS_ENV_VAR, str(tmp_path / "missing-env"))
        with pytest.raises(ChamoisUnavailableError, match="FUNSUITE_CHAMOIS_ENV names"):
            run_chamois_predict(_inputs(), tmp_path / "work")
        with pytest.raises(ValueError, match="no GenBank record"):
            run_chamois_predict([], tmp_path / "work")

    def test_standalone_payload_lists_refused_records(self, fake_env, tmp_path: Path) -> None:
        broken = tmp_path / "no_cds.gbk"
        record = read_genbank_records(TERPENE)[0]
        record.features = [f for f in record.features if f.type != "CDS"]
        SeqIO.write([record], broken, "genbank")
        payload = run_chamois_payload([GLIOTOXIN, TERPENE, broken], tmp_path / "work")
        assert payload["tool"] == "chamois" and payload["method"] == METHOD
        assert [r["record_name"] for r in payload["results"]] == ["NC_007199", "KV441386"]
        assert list(payload["failures"]) == ["no_cds.gbk:KV441386"]
        with pytest.raises(ChamoisError, match="no GenBank record CHAMOIS can be given"):
            run_chamois_payload([broken], tmp_path / "work2")

    def test_standalone_payload_stages_a_repeated_file_once(self, fake_env, tmp_path: Path) -> None:
        payload = run_chamois_payload([GLIOTOXIN, TERPENE, GLIOTOXIN, TERPENE], tmp_path / "work")
        assert payload["records_submitted"] == 2
        assert [r["genbank_file"] for r in payload["results"]] == [GLIOTOXIN.name, TERPENE.name]
        assert len(list(SeqIO.parse(tmp_path / "work" / "chamois_input.gbk", "genbank"))) == 2


class TestHealth:
    def test_ready_with_its_environment(self, fake_env) -> None:
        health = check_tool_health("chamois")
        assert health["ready"], health["errors"]
        assert health["binaries"] == {"chamois": True}
        assert health["version"] == "0.2.2"
        assert health["assets"] == {"bundled_model_and_hmms": True}

    def test_a_package_without_its_model_is_not_ready(self, fake_env) -> None:
        (fake_env["package"] / "predictor" / "predictor.json").unlink()
        health = check_chamois_health()
        assert not health["ready"]
        assert any("predictor.json" in err and "chamois.yaml" in err for err in health["errors"])

    def test_not_ready_without_its_environment(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("PATH", str(tmp_path))
        health = check_chamois_health()
        assert not health["ready"]
        assert chamois_binary_path() is None
        assert any("funsuite setup --tools chamois" in err and CHAMOIS_ENV_VAR in err for err in health["errors"])

    def test_chemical_classification_gates_on_chamois_only_when_requested(self) -> None:
        """CHAMOIS is opt-in (decision 15, T101): a run that does not ask for it verifies nothing."""
        assert required_tools_for_step("chemical_classification", chamois=True)[-1] == "chamois"
        assert "chamois" not in required_tools_for_step("chemical_classification")

    def test_the_composite_classify_check_reads_right_with_chamois_off(self, fake_env) -> None:
        """`chemical_classification` is Chemical Classification without CHAMOIS; CHAMOIS is its own tool, ready or not, and setup
        still selects and checks it (opt-in governs running, never installing)."""
        from unittest import mock

        from funsuite_bgc_np.setup_tools import setup_plan

        with mock.patch("funsuite_bgc_np.setup_tools._composite_health", return_value={"ready": True}) as composite:
            check_tool_health("chemical_classification")
        composite.assert_called_once_with("chemical_classification", ["npclassifier", "classyfire"])  # BGC-MAC is opt-in (T455)
        assert [step.tool for step in setup_plan(["chemical_classification"])][-1] == "chamois"
        assert check_tool_health("chamois")["ready"]


# ---------------------------------------------------------------------------------------------
# Chemical Classification: one CHAMOIS run per sample, a separate producer from ClassyFire
# ---------------------------------------------------------------------------------------------


def _consolidated(bgc_id: str, scaffold: str, start: int, end: int, region_id: str | None) -> dict:
    """A BGC Mining record: the scaffold, the 1-based span and, when given, the antiSMASH region."""
    evidence = (
        [ToolEvidence(tool_name="antiSMASH_8", original_id=region_id, raw_class="NRPS", start=start, end=end)]
        if region_id
        else []
    )
    return ConsolidatedBGC(
        consolidated_id=bgc_id,
        scaffold=scaffold,
        consensus_class="NRPS",
        consensus_tier="High",
        max_start=start,
        max_end=end,
        tool_predictions=evidence,
        mobilome=MobilomeContext(),
    ).model_dump(mode="json")


def _sample(tmp_path: Path, *, second_region: bool = False, named_region_missing: bool = False) -> Path:
    """Chemical Structure report + BGC Mining report + antiSMASH regions (spans: ``Orig. start + 1`` .. ``Orig. end``).

    BGC_003 is a BGC antiSMASH did not predict (no antiSMASH evidence, no region of its scaffold): CHAMOIS skips it (T631).
    ``named_region_missing`` adds BGC_006, whose antiSMASH evidence names a region the tree holds no file of: a miss, not a skip."""
    sample_dir = tmp_path / "sample"
    (sample_dir / "chemical_structure").mkdir(parents=True)
    (sample_dir / "consolidated").mkdir()
    antismash = sample_dir / "antismash"
    antismash.mkdir()
    shutil.copy(GLIOTOXIN, antismash / GLIOTOXIN.name)
    shutil.copy(TERPENE, antismash / TERPENE.name)
    bgcs = [
        _consolidated("BGC_001_NC_007199.1", "NC_007199.1", 9538, 110042, "region001"),
        _consolidated("BGC_002_KV441386.1", "KV441386.1", 171220, 202804, "region001"),
        _consolidated("BGC_003_NC_000000.1", "NC_000000.1", 1000, 5000, None),
    ]
    if named_region_missing:
        bgcs.append(_consolidated("BGC_006_NC_000001.1", "NC_000001.1", 1000, 5000, "region001"))
    if second_region:
        # The same region again, as antiSMASH would write a second region of the scaffold.
        moved = GLIOTOXIN.read_text(encoding="utf-8").replace(
            "Orig. start :: 9537", "Orig. start :: 499999"
        ).replace("Orig. end   :: 110042", "Orig. end   :: 600000")
        (antismash / "NC_007199.1.region002.gbk").write_text(moved, encoding="utf-8")
        # A BGC inside region002 that no antiSMASH evidence names (e.g. FunBGCeX only).
        bgcs.append(_consolidated("BGC_004_NC_007199.1", "NC_007199.1", 510000, 590000, None))
    predictions = [{"bgc_id": b["consolidated_id"], "consensus_class": b["consensus_class"]} for b in bgcs]
    (sample_dir / "chemical_structure" / "chemical_structure.json").write_text(
        json.dumps({"predictions": predictions}), encoding="utf-8"
    )
    (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text(
        json.dumps({"sample_id": "sample", "created_at": "2026-09-29T00:00:00+00:00", "bgcs": bgcs}),
        encoding="utf-8",
    )
    return sample_dir


def _shared_region_sample(tmp_path: Path) -> Path:
    """``_sample`` plus BGC_005, a second BGC inside the gliotoxin region (no antiSMASH evidence, so
    its coordinates locate the region BGC_001 already reads)."""
    sample_dir = _sample(tmp_path)
    consolidated = sample_dir / "consolidated" / "fungi_bgc_consolidated.json"
    report = json.loads(consolidated.read_text(encoding="utf-8"))
    report["bgcs"].append(_consolidated("BGC_005_NC_007199.1", "NC_007199.1", 20000, 30000, None))
    consolidated.write_text(json.dumps(report), encoding="utf-8")
    chemical_structure = sample_dir / "chemical_structure" / "chemical_structure.json"
    predictions = json.loads(chemical_structure.read_text(encoding="utf-8"))
    predictions["predictions"].append({"bgc_id": "BGC_005_NC_007199.1", "consensus_class": "NRPS"})
    chemical_structure.write_text(json.dumps(predictions), encoding="utf-8")
    return sample_dir


def _classify(sample_dir: Path, **kwargs):
    return ChemicalClassifier().process_sample(
        sample_dir, skip_npclassifier=True, skip_classyfire=True, **kwargs
    )


class TestChemicalClassification:
    def test_every_region_in_one_run_and_every_miss_recorded(self, fake_env, tmp_path: Path) -> None:
        fake_env["export_with"](["bgc00001", "bgc00002"])
        sample_dir = _sample(tmp_path, named_region_missing=True)
        report = _classify(sample_dir, chamois=True)
        gliotoxin, terpene, skipped, orphan = report.classifications
        assert gliotoxin.chamois is not None and terpene.chamois is not None
        assert gliotoxin.chamois.genbank_file == GLIOTOXIN.name and len(gliotoxin.chamois.classes) == 5
        assert terpene.chamois.record_name == "KV441386" and len(terpene.chamois.classes) == 3
        assert gliotoxin.metadata["provenance"]["chamois"] == METHOD
        # A separate producer: CHAMOIS never fills ClassyFire's fields.
        assert gliotoxin.classyfire_kingdom is None and gliotoxin.classyfire_superclass is None
        assert gliotoxin.metadata["provenance"]["classyfire"] == METHOD_NOT_COMPUTED
        assert orphan.chamois is None and orphan.metadata["provenance"]["chamois"] == METHOD_NOT_COMPUTED
        meta = report.metadata
        assert meta["chamois_classified"] == 2 and meta["chamois_skipped"] is False
        assert meta["chamois_reason"] is None
        # Only the BGC whose antiSMASH evidence names a region the tree lacks is a miss: the BGC antiSMASH did not predict is a skip (T631).
        assert [w["bgc_id"] for w in meta["chamois_warnings"]] == ["BGC_006_NC_000001.1"]
        assert meta["chamois_no_antismash_region"] == 1
        # Each record says it asked, and why a BGC got no prediction (T101).
        assert [c.metadata["chamois_requested"] for c in report.classifications] == [True, True, True, True]
        assert "chamois_error" not in gliotoxin.metadata and "chamois_error" not in terpene.metadata
        assert skipped.chamois is None and skipped.metadata["chamois_error"] == CHAMOIS_NO_ANTISMASH_REGION_REASON
        assert orphan.metadata["chamois_error"] == meta["chamois_warnings"][0]["message"]
        assert meta["chamois"]["method"] == METHOD and meta["chamois"]["records_predicted"] == 2
        workdir = sample_dir / "chemical_classification" / "chamois"
        assert (workdir / "chamois_input.gbk").is_file() and (workdir / "chamois_predictions.json").is_file()
        # The JSON record round-trips through the contract.
        saved = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert ChemicalClassification.model_validate(saved["classifications"][0]).chamois == gliotoxin.chamois
        with open(sample_dir / "chemical_classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh, delimiter="\t"))
        assert rows[0]["chamois_classes"].startswith("CHEMONTID:0000278 Organonitrogen compounds (0.937)")
        assert rows[0]["chamois_classes"].count("; ") == 4
        assert rows[2]["chamois_classes"] == "N/A" and rows[3]["chamois_classes"] == "N/A"

    def test_a_skip_locus_gets_its_chamois_prediction_like_any_other_route(self, fake_env, tmp_path: Path) -> None:
        """T230, decision D14: ``SKIP`` is no structure routing only. CHAMOIS reads the region GenBank, so a record
        whose Chemical Structure route is ``SKIP`` (and one with no route at all) is staged, predicted and recorded exactly alike."""
        fake_env["export_with"](["bgc00001", "bgc00002"])
        plain_dir = _sample(tmp_path / "plain")
        plain = _classify(plain_dir, chamois=True)
        routed_dir = _sample(tmp_path / "routed")
        chemical_structure = routed_dir / "chemical_structure" / "chemical_structure.json"
        data = json.loads(chemical_structure.read_text(encoding="utf-8"))
        for prediction in data["predictions"]:
            prediction.update(
                structure_route="SKIP",
                structure_source="none",
                route_reasons=[{"code": "no_core_enzyme", "gate": None, "core": None, "message": "no routing tool named a core"}],
            )
        chemical_structure.write_text(json.dumps(data), encoding="utf-8")
        routed = _classify(routed_dir, chamois=True)
        assert [c.structure_route for c in routed.classifications] == ["SKIP"] * 3
        assert [c.structure_route for c in plain.classifications] == [None] * 3
        for with_route, without in zip(routed.classifications, plain.classifications, strict=True):
            assert with_route.chamois == without.chamois
            assert with_route.metadata["chamois_requested"] is True and without.metadata["chamois_requested"] is True
            # (the one miss names its sample's own directory: compare the text with it taken out)
            assert str(with_route.metadata.get("chamois_error")).replace(str(routed_dir), "<S>") == str(
                without.metadata.get("chamois_error")
            ).replace(str(plain_dir), "<S>")
            assert with_route.funsuite_rule_based_class == without.funsuite_rule_based_class == "NRP"
        assert routed.metadata["chamois_classified"] == plain.metadata["chamois_classified"] == 2
        assert [(w["bgc_id"], w["message"].replace(str(routed_dir), "<S>")) for w in routed.metadata["chamois_warnings"]] == [
            (w["bgc_id"], w["message"].replace(str(plain_dir), "<S>")) for w in plain.metadata["chamois_warnings"]
        ]
        assert routed.metadata["chamois"]["records_predicted"] == plain.metadata["chamois"]["records_predicted"] == 2

    def test_not_requested_runs_nothing_and_says_so(self, fake_env, tmp_path: Path) -> None:
        """CHAMOIS is opt-in (T101): the default run makes no CHAMOIS call and the report states
        "not requested", which is not missing data (no warning, no error, every record says so)."""
        sample_dir = _sample(tmp_path)
        report = _classify(sample_dir)
        assert all(c.chamois is None for c in report.classifications)
        assert all(c.metadata["provenance"]["chamois"] == METHOD_NOT_COMPUTED for c in report.classifications)
        meta = report.metadata
        assert meta["chamois_skipped"] is True and meta["chamois"] is None
        assert meta["chamois_reason"].startswith("not requested (opt-in: --chamois")
        assert meta["chamois_classified"] == 0 and meta["chamois_warnings"] == []
        assert all(c.metadata["chamois_requested"] is False for c in report.classifications)
        assert all("chamois_error" not in c.metadata for c in report.classifications)
        assert not fake_env["args"].exists()
        assert not (sample_dir / "chemical_classification" / "chamois").exists()
        # The saved report round-trips, the record still says "not requested".
        saved = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert saved["metadata"]["chamois_reason"] == meta["chamois_reason"]
        assert saved["classifications"][0]["metadata"]["chamois_requested"] is False

    def test_the_removed_keyword_is_gone(self, fake_env, tmp_path: Path) -> None:
        with pytest.raises(TypeError):
            _classify(_sample(tmp_path), skip_chamois=True)

    def test_a_region_shared_by_several_bgcs_is_predicted_once(self, fake_env, tmp_path: Path, monkeypatch) -> None:
        """Problem 37: BGC_001 and BGC_005 read the same region file; it is staged and predicted
        once, and both get the identical prediction (T101)."""
        fake_env["export_with"](["bgc00001", "bgc00002"])
        sample_dir = _shared_region_sample(tmp_path)
        staged_counts: list[int] = []
        real_stage = chamois_mod.stage_chamois_input

        def counting_stage(inputs, path):
            staged_counts.append(len(inputs))
            return real_stage(inputs, path)

        monkeypatch.setattr(chamois_mod, "stage_chamois_input", counting_stage)
        report = _classify(sample_dir, chamois=True)
        by_id = {c.bgc_id: c for c in report.classifications}
        first, shared = by_id["BGC_001_NC_007199.1"], by_id["BGC_005_NC_007199.1"]
        assert first.metadata["region_genbank_file"] == shared.metadata["region_genbank_file"]
        # One staged record per distinct region file: gliotoxin (two BGCs) and terpene; the orphan has none.
        assert staged_counts == [2]
        staged = [r.name for r in SeqIO.parse(sample_dir / "chemical_classification" / "chamois" / "chamois_input.gbk", "genbank")]
        assert staged == ["bgc00001", "bgc00002"]
        assert shared.chamois is not None and shared.chamois == first.chamois
        assert shared.chamois is not first.chamois  # a copy: no aliasing between records
        assert len(shared.chamois.classes) == 5 and shared.metadata["chamois_requested"] is True
        assert report.metadata["chamois_classified"] == 3
        assert report.metadata["chamois"]["records_submitted"] == 2 == report.metadata["chamois"]["records_predicted"]

    def test_a_host_without_chamois_is_recorded_not_skipped(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setenv(CHAMOIS_ENV_VAR, str(tmp_path / "missing-env"))
        report = _classify(_sample(tmp_path), chamois=True)
        warnings = report.metadata["chamois_warnings"]
        assert len(warnings) == 1 and warnings[0]["message"].startswith("CHAMOIS not run:")
        assert all(c.chamois is None for c in report.classifications)
        # A requested run that could not run says why in every record: not "not requested".
        assert all(c.metadata["chamois_requested"] is True for c in report.classifications)
        gliotoxin, terpene, skipped = report.classifications
        assert gliotoxin.metadata["chamois_error"] == terpene.metadata["chamois_error"] == warnings[0]["message"]
        # ... but a BGC antiSMASH did not predict was never asked about CHAMOIS, so the host's state is no reason of its own (T631).
        assert skipped.metadata["chamois_error"] == CHAMOIS_NO_ANTISMASH_REGION_REASON

    def test_a_failed_run_is_recorded(self, fake_env, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setenv("FAKE_CHAMOIS_EXIT", "2")
        report = _classify(_sample(tmp_path), chamois=True)
        assert any("CHAMOIS run failed" in w["message"] for w in report.metadata["chamois_warnings"])
        assert report.metadata["chamois_classified"] == 0
        # The BGCs with a region name the failed run; the one antiSMASH did not predict says so.
        errors = {c.bgc_id: c.metadata["chamois_error"] for c in report.classifications}
        assert "CHAMOIS run failed" in errors["BGC_001_NC_007199.1"] == errors["BGC_002_KV441386.1"]
        # a BGC antiSMASH did not predict was never an item of the run (T631)
        assert errors["BGC_003_NC_000000.1"] == CHAMOIS_NO_ANTISMASH_REGION_REASON

    def test_each_bgc_of_a_multi_region_scaffold_gets_its_own_region(self, fake_env, tmp_path: Path) -> None:
        """The scaffold-wide glob handed every BGC of a scaffold its first region (T51 refused
        it); each BGC now gets the region its coordinates fall in (T102)."""
        fake_env["export_with"](["bgc00001", "bgc00004"])  # rows for BGC_001 and BGC_004
        sample_dir = _sample(tmp_path, second_region=True)
        report = _classify(sample_dir, chamois=True)
        by_id = {c.bgc_id: c for c in report.classifications}
        first, second = by_id["BGC_001_NC_007199.1"], by_id["BGC_004_NC_007199.1"]
        assert first.chamois.genbank_file == "NC_007199.1.region001.gbk"
        assert second.chamois.genbank_file == "NC_007199.1.region002.gbk"
        assert second.metadata["region_genbank_file"] == "antismash/NC_007199.1.region002.gbk"
        assert by_id["BGC_003_NC_000000.1"].metadata["region_genbank_file"] is None
        staged = [r.description for r in SeqIO.parse(sample_dir / "chemical_classification" / "chamois" / "chamois_input.gbk", "genbank")]
        assert len(staged) == 3  # BGC_001, the terpene, BGC_004; the orphan has no region
        warnings = {w["bgc_id"]: w["message"] for w in report.metadata["chamois_warnings"]}
        assert warnings == {"BGC_002_KV441386.1": "the CHAMOIS output has no row for this record"}
        # the BGC no antiSMASH region covers is a skip, not a miss (T631)
        assert by_id["BGC_003_NC_000000.1"].metadata["chamois_error"] == CHAMOIS_NO_ANTISMASH_REGION_REASON


# ---------------------------------------------------------------------------------------------
# A BGC antiSMASH did not predict is not one CHAMOIS reads (T631, board decision 73)
# ---------------------------------------------------------------------------------------------


def _fbgm_corefinder_sample(tmp_path: Path, *, with_slice: bool = False, in_consolidated_report: bool = True) -> Path:
    """The shape of ``SSB000756.1``: one BGC called by f-BGM and CoreFinder only, a scaffold whose antiSMASH directory holds no region file."""
    sample_dir = tmp_path / "SSB000756.1"
    (sample_dir / "chemical_structure").mkdir(parents=True)
    (sample_dir / "consolidated").mkdir()
    (sample_dir / "antismash").mkdir()
    (sample_dir / "antismash" / "SSB000756.1.gbk").write_text("LOCUS x\n", encoding="utf-8")  # the whole record, not a region
    bgc = ConsolidatedBGC(
        consolidated_id="BGC_001_SSB000756.1",
        scaffold="SSB000756.1",
        consensus_class="Other",
        consensus_tier="Low",
        max_start=1,
        max_end=40000,
        tool_predictions=[
            ToolEvidence(tool_name="f-BGM", original_id="fbgm_1", raw_class="Other", start=1, end=40000),
            ToolEvidence(tool_name="CoreFinder", original_id="cf_1", raw_class="Other", start=1, end=40000),
        ],
        mobilome=MobilomeContext(),
    ).model_dump(mode="json")
    (sample_dir / "chemical_structure" / "chemical_structure.json").write_text(
        json.dumps({"predictions": [{"bgc_id": bgc["consolidated_id"], "consensus_class": "Other", "structure_route": "SKIP", "structure_source": "none"}]}),
        encoding="utf-8",
    )
    (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text(
        json.dumps({"sample_id": sample_dir.name, "created_at": "2026-11-01T00:00:00+00:00", "bgcs": [bgc] if in_consolidated_report else []}),
        encoding="utf-8",
    )
    if with_slice:
        from Bio.Seq import Seq
        from Bio.SeqFeature import FeatureLocation, SeqFeature
        from Bio.SeqRecord import SeqRecord

        from funsuite_bgc_np.consolidation.genome_io import export_cluster_genbanks

        scaffold = SeqRecord(Seq("a" * 41000), id="SSB000756.1", name="SSB000756.1")
        scaffold.annotations["molecule_type"] = "DNA"
        scaffold.features = [SeqFeature(FeatureLocation(9, 309, strand=1), type="CDS", qualifiers={"locus_tag": ["g1"], "translation": ["M" * 99]})]
        export = export_cluster_genbanks({"SSB000756.1": scaffold}, [ConsolidatedBGC.model_validate(bgc)], sample_dir / "consolidated")
        assert len(export.usable) == 1
    return sample_dir


class TestNoAntismashRegion:
    def test_no_region_in_the_sample_starts_no_chamois_and_the_step_is_not_failed(self, fake_env, tmp_path: Path, monkeypatch) -> None:
        """The user's rule of 2026-11-01: with no antiSMASH BGC, CHAMOIS is skipped. No process starts (nothing is even health-checked),
        the report says so, and Chemical Classification is `complete`, not `failed` (the real SSB000756.1 ended failed)."""
        def never(*args, **kwargs):
            raise AssertionError("CHAMOIS must not be started when no BGC has an antiSMASH region")

        monkeypatch.setattr(chamois_mod, "run_chamois_predict", never)
        monkeypatch.setattr(chamois_mod, "check_chamois_health", never)
        sample_dir = _fbgm_corefinder_sample(tmp_path)
        report = _classify(sample_dir, chamois=True)
        meta = report.metadata
        assert meta["chamois_skipped"] is True and meta["chamois_reason"] == CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON
        assert not meta["chamois_reason"].startswith("not requested"), "the run asked: this is not the opt-in text"
        assert meta["chamois"] is None and meta["chamois_classified"] == 0 and meta["chamois_warnings"] == []
        assert meta["chamois_no_antismash_region"] == 1
        (record,) = report.classifications
        assert record.chamois is None and record.metadata["chamois_requested"] is True
        assert record.metadata["chamois_error"] == CHAMOIS_NO_ANTISMASH_REGION_REASON
        assert record.metadata["region_genbank_file"] is None
        assert not fake_env["args"].exists() and not (sample_dir / "chemical_classification" / "chamois").exists()
        status = report.step_status
        by_tool = {entry.tool: entry for entry in status.tools}
        assert status.level == "complete", status.summary
        assert by_tool["chamois"].state == "no_items" and (by_tool["chamois"].eligible, by_tool["chamois"].missing) == (0, 0)
        # the saved report carries the same
        saved = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert saved["metadata"]["chamois_reason"] == CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON
        assert saved["step_status"]["level"] == "complete"

    def test_a_missing_chamois_environment_is_no_failure_when_nothing_is_eligible(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setenv(CHAMOIS_ENV_VAR, str(tmp_path / "missing-env"))
        report = _classify(_fbgm_corefinder_sample(tmp_path), chamois=True)
        assert report.metadata["chamois_warnings"] == [] and report.step_status.level == "complete"

    def test_the_slice_consolidation_cut_is_no_antismash_region(self, fake_env, tmp_path: Path) -> None:
        """A BGC only f-BGM and CoreFinder called has a slice in consolidated/clusters/ (CoreFinder's input): CHAMOIS is still skipped for it."""
        sample_dir = _fbgm_corefinder_sample(tmp_path, with_slice=True)
        assert (sample_dir / "consolidated" / "clusters" / "BGC_001_SSB000756.1.gbk").is_file()
        report = _classify(sample_dir, chamois=True)
        (record,) = report.classifications
        assert record.chamois is None and record.metadata["chamois_error"] == CHAMOIS_NO_ANTISMASH_REGION_REASON
        assert report.metadata["chamois_skipped"] is True and not fake_env["args"].exists()

    def test_the_eligible_bgcs_alone_are_counted(self, fake_env, tmp_path: Path) -> None:
        fake_env["export_with"](["bgc00001", "bgc00002"])
        report = _classify(_sample(tmp_path), chamois=True)  # two BGCs with a region, BGC_003 antiSMASH did not predict
        chamois = {entry.tool: entry for entry in report.step_status.tools}["chamois"]
        assert (chamois.state, chamois.eligible, chamois.answered, chamois.missing) == ("answered", 2, 2, 0)
        assert report.step_status.level == "complete"
        assert report.metadata["chamois_skipped"] is False and report.metadata["chamois_reason"] is None

    def test_a_region_antismash_evidence_names_but_the_tree_lacks_is_still_a_miss(self, fake_env, tmp_path: Path) -> None:
        """Not a proof that antiSMASH predicted nothing: the BGC's own antiSMASH evidence names a region, so the missing file is a defect."""
        fake_env["export_with"](["bgc00001", "bgc00002"])
        report = _classify(_sample(tmp_path, named_region_missing=True), chamois=True)
        miss = report.classifications[3]
        assert miss.bgc_id == "BGC_006_NC_000001.1" and "no region GenBank file located" in miss.metadata["chamois_error"]
        chamois = {entry.tool: entry for entry in report.step_status.tools}["chamois"]
        assert (chamois.state, chamois.eligible, chamois.answered, chamois.missing) == ("degraded", 3, 2, 1)
        assert report.step_status.level == "degraded"

    def test_a_bgc_with_no_consolidated_record_is_still_a_miss(self, fake_env, tmp_path: Path) -> None:
        """Without its consolidated record nothing says whether antiSMASH predicted a BGC there: the miss is recorded, never skipped."""
        report = _classify(_fbgm_corefinder_sample(tmp_path, in_consolidated_report=False), chamois=True)
        (record,) = report.classifications
        assert "no region GenBank file" in record.metadata["chamois_error"]
        assert record.metadata["chamois_error"] != CHAMOIS_NO_ANTISMASH_REGION_REASON
        assert report.metadata["chamois_skipped"] is False and report.metadata["chamois_no_antismash_region"] == 0
        assert report.step_status.level == "failed"

    def test_not_requested_is_unchanged(self, tmp_path: Path) -> None:
        report = _classify(_fbgm_corefinder_sample(tmp_path))
        (record,) = report.classifications
        assert record.metadata["chamois_requested"] is False and "chamois_error" not in record.metadata
        assert report.metadata["chamois_reason"].startswith("not requested") and report.metadata["chamois_no_antismash_region"] == 0

    def test_bgc_mac_is_skipped_for_a_bgc_antismash_did_not_predict_and_the_step_is_not_failed(self, tmp_path: Path) -> None:
        """T634 (board decision 74): BGC-MAC follows CHAMOIS's rule. The real SSB000756.1 (one BGC called by f-BGM and CoreFinder, no antiSMASH region) ended
        `failed` with `--bgc-mac`; it is `complete` now, and no BGC-MAC process starts (not even its asset check)."""
        from unittest.mock import patch

        def never(*args, **kwargs):
            raise AssertionError("no BGC has an antiSMASH region, so BGC-MAC must not be started")

        with (
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", never),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", never),
        ):
            sample_dir = _fbgm_corefinder_sample(tmp_path)
            report = _classify(sample_dir, bgc_mac=True)
        meta = report.metadata
        assert meta["bgc_mac"] == "requested" and meta["bgc_mac_skipped"] is True
        assert meta["bgc_mac_reason"] == BGC_MAC_NO_ANTISMASH_REGION_SAMPLE_REASON and not meta["bgc_mac_reason"].startswith("not requested")
        assert meta["bgc_mac_warnings"] == [] and meta["bgc_mac_classified"] == 0 and meta["bgc_mac_no_antismash_region"] == 1
        (record,) = report.classifications
        assert record.bgc_mac_prediction is None and record.metadata["bgc_mac_requested"] is True
        assert record.metadata["bgc_mac_error"] == BGC_MAC_NO_ANTISMASH_REGION_REASON == CHAMOIS_NO_ANTISMASH_REGION_REASON
        assert record.metadata["region_genbank_file"] is None
        by_tool = {entry.tool: entry for entry in report.step_status.tools}
        assert report.step_status.level == "complete", report.step_status.summary
        assert by_tool["bgc_mac"].state == "no_items" and (by_tool["bgc_mac"].eligible, by_tool["bgc_mac"].missing) == (0, 0)
        saved = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert saved["metadata"]["bgc_mac_reason"] == BGC_MAC_NO_ANTISMASH_REGION_SAMPLE_REASON and saved["step_status"]["level"] == "complete"

    def test_bgc_mac_scores_the_eligible_bgcs_alone_and_skips_the_other_with_no_warning(self, tmp_path: Path) -> None:
        from unittest.mock import MagicMock, patch

        terpene = {"top_class": "Terpene", "confidence": 0.9, "probabilities": {"Terpene": 0.9}, "method": "upstream:bgc-mac", "warnings": []}
        batch = MagicMock(return_value={"mac": {"0": {"result": terpene}, "1": {"result": terpene}}})
        with (
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value={"ready": True, "errors": []}),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
        ):
            report = _classify(_sample(tmp_path), bgc_mac=True)  # two BGCs with a region; BGC_003 antiSMASH did not predict
        assert sorted(batch.call_args.kwargs["mac_jobs"]) == ["0", "1"], "one driver job for each eligible BGC, none for the skipped one"
        first, second, skipped = report.classifications
        assert (first.bgc_mac_prediction, second.bgc_mac_prediction, skipped.bgc_mac_prediction) == ("Terpene", "Terpene", None)
        assert skipped.metadata["bgc_mac_error"] == BGC_MAC_NO_ANTISMASH_REGION_REASON
        assert "bgc_mac_error" not in first.metadata
        meta = report.metadata
        assert meta["bgc_mac_warnings"] == [] and meta["bgc_mac_no_antismash_region"] == 1
        assert meta["bgc_mac_skipped"] is False and meta["bgc_mac_reason"] is None and meta["bgc_mac_classified"] == 2
        mac = {entry.tool: entry for entry in report.step_status.tools}["bgc_mac"]
        assert (mac.state, mac.eligible, mac.answered, mac.missing) == ("answered", 2, 2, 0) and report.step_status.level == "complete"

    def test_one_flag_serves_both_tools_and_a_missing_environment_is_no_failure_when_nothing_is_eligible(self, fake_env, tmp_path: Path) -> None:
        """BGC-MAC and CHAMOIS asked together for the SSB000756.1 shape: neither starts, the same text is in both errors, the step is complete."""
        from unittest.mock import patch

        def never(*args, **kwargs):
            raise AssertionError("not started")

        with patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", never):
            report = _classify(_fbgm_corefinder_sample(tmp_path), bgc_mac=True, chamois=True)
        (record,) = report.classifications
        assert record.metadata["bgc_mac_error"] == record.metadata["chamois_error"] == CHAMOIS_NO_ANTISMASH_REGION_REASON
        assert report.metadata["bgc_mac_skipped"] is True and report.metadata["chamois_skipped"] is True
        assert not fake_env["args"].exists() and report.step_status.level == "complete"
        by_tool = {entry.tool: entry for entry in report.step_status.tools}
        assert by_tool["bgc_mac"].state == by_tool["chamois"].state == "no_items"

    def test_a_region_antismash_evidence_names_but_the_tree_lacks_is_still_a_bgc_mac_miss(self, tmp_path: Path) -> None:
        """Not a proof that antiSMASH predicted nothing: the miss is recorded for BGC-MAC exactly as for CHAMOIS."""
        from unittest.mock import MagicMock, patch

        terpene = {"top_class": "Terpene", "confidence": 0.9, "probabilities": {"Terpene": 0.9}, "method": "upstream:bgc-mac", "warnings": []}
        batch = MagicMock(return_value={"mac": {"0": {"result": terpene}, "1": {"result": terpene}}})
        with (
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value={"ready": True, "errors": []}),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", batch),
        ):
            report = _classify(_sample(tmp_path, named_region_missing=True), bgc_mac=True)
        miss = report.classifications[3]
        assert miss.bgc_id == "BGC_006_NC_000001.1" and "no region GenBank file located" in miss.metadata["bgc_mac_error"]
        assert [w["bgc_id"] for w in report.metadata["bgc_mac_warnings"]] == ["BGC_006_NC_000001.1"]
        mac = {entry.tool: entry for entry in report.step_status.tools}["bgc_mac"]
        assert (mac.state, mac.eligible, mac.answered, mac.missing) == ("degraded", 3, 2, 1) and report.step_status.level == "degraded"

    def test_a_bgc_with_no_consolidated_record_is_still_a_bgc_mac_miss(self, tmp_path: Path) -> None:
        from unittest.mock import patch

        def never(*args, **kwargs):
            raise AssertionError("no region file, so no BGC-MAC driver run")

        with (
            patch("funsuite_bgc_np.bgc_mac_map.check_bgc_mac_map_assets", return_value={"ready": True, "errors": []}),
            patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", never),
        ):
            report = _classify(_fbgm_corefinder_sample(tmp_path, in_consolidated_report=False), bgc_mac=True)
        (record,) = report.classifications
        assert "no region GenBank file" in record.metadata["bgc_mac_error"] and record.metadata["bgc_mac_error"] != BGC_MAC_NO_ANTISMASH_REGION_REASON
        assert report.metadata["bgc_mac_skipped"] is False and report.metadata["bgc_mac_no_antismash_region"] == 0
        mac = {entry.tool: entry for entry in report.step_status.tools}["bgc_mac"]
        assert (mac.state, mac.eligible, mac.missing) == ("failed", 1, 1) and report.step_status.level == "failed"

    def test_a_run_that_did_not_ask_for_bgc_mac_is_unchanged(self, tmp_path: Path) -> None:
        report = _classify(_fbgm_corefinder_sample(tmp_path))
        (record,) = report.classifications
        assert record.metadata["bgc_mac_requested"] is False and record.metadata["bgc_mac_error"].startswith("skipped (BGC-MAC is opt-in")
        assert report.metadata["bgc_mac_no_antismash_region"] == 0 and report.metadata["bgc_mac_skipped"] is True
        assert report.metadata["bgc_mac_reason"].startswith("not requested")
        mac = {entry.tool: entry for entry in report.step_status.tools}["bgc_mac"]
        assert mac.state == "not_requested"


class TestNoAntismashRegionOnEveryPath:
    def test_the_cli_says_it_and_exits_0(self, fake_env, tmp_path: Path, capsys) -> None:
        from funsuite_bgc_np.cli import main

        sample_dir = _fbgm_corefinder_sample(tmp_path)
        code = main(["chemical-classification", str(sample_dir), "--skip-npclassifier", "--skip-classyfire", "--chamois",
                     "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        out = capsys.readouterr().out
        assert "1 CHAMOIS skipped: antiSMASH predicted no BGC there" in out and "miss" not in out.split("CHAMOIS", 1)[1]
        assert not fake_env["args"].exists()

    def test_the_cli_says_bgc_mac_skipped_and_exits_0(self, tmp_path: Path, capsys, monkeypatch) -> None:
        """T634: `funsuite chemical-classification --bgc-mac` on the SSB000756.1 shape ends complete and says it (the CLI's pre-flight of BGC-MAC is stood in for)."""
        from unittest.mock import patch

        from funsuite_bgc_np import cli
        from funsuite_bgc_np.cli import main

        def never(*args, **kwargs):
            raise AssertionError("BGC-MAC must not be started")

        sample_dir = _fbgm_corefinder_sample(tmp_path)
        with patch.object(cli, "ensure_tool_ready"), patch("funsuite_bgc_np.bgc_mac_map.run_bgc_mac_map_batch", never):
            code = main(["chemical-classification", str(sample_dir), "--skip-npclassifier", "--skip-classyfire", "--bgc-mac", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        out = capsys.readouterr().out
        assert "1 BGC-MAC skipped: antiSMASH predicted no BGC there" in out
        saved = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert saved["step_status"]["level"] == "complete" and saved["metadata"]["bgc_mac_no_antismash_region"] == 1

    def test_the_web_job_card_says_skipped_and_not_not_requested(self, tmp_path: Path) -> None:
        from funsuite_bgc_np.server import pipeline_runner
        from funsuite_bgc_np.server.job_manager import JobManager

        jm = JobManager()
        jm.create_job(job_id="j", sample_name="S", input_path="in", output_dir="out")
        report = Path("results/S/chemical_classification/chemical_classification.json")
        pipeline_runner._report_chamois_status(
            jm, "j", {"chamois_skipped": True, "chamois_reason": CHAMOIS_NO_ANTISMASH_REGION_SAMPLE_REASON}, report
        )
        card = jm.get_job("j").tools["chamois"]
        assert card.status == "bypassed" and card.log_snippet == pipeline_runner.CHAMOIS_NO_ANTISMASH_REGION
        assert card.log_snippet.startswith("Skipped:") and "Not requested" not in card.log_snippet
        # a run that was not asked keeps its card
        pipeline_runner._report_chamois_status(jm, "j", {"chamois_skipped": True, "chamois_reason": "not requested (opt-in: ...)"}, report)
        assert jm.get_job("j").tools["chamois"].log_snippet == pipeline_runner.CHAMOIS_NOT_REQUESTED
        # some BGCs skipped, the others predicted: the card names the skipped ones
        pipeline_runner._report_chamois_status(
            jm, "j", {"chamois_classified": 2, "chamois": {"records_predicted": 2, "version": "0.2.2"}, "chamois_warnings": [], "chamois_no_antismash_region": 1}, report
        )
        card = jm.get_job("j").tools["chamois"]
        assert card.status == "completed" and "1 BGC(s) skipped: antiSMASH predicted no BGC there" in card.log_snippet

    def test_snakemake_passes_the_same_flag_to_the_same_command(self) -> None:
        """Snakemake and the web job reach this rule through `funsuite chemical-classification --chamois` / `process_sample(chamois=...)`:
        there is no second implementation of the eligibility, and no CHAMOIS output file the rule would then miss."""
        root = Path(__file__).resolve().parents[1]
        rule = (root / "workflow" / "rules" / "chemical_classification.smk").read_text(encoding="utf-8")
        outputs = rule.split("    output:", 1)[1].split("    log:", 1)[0]
        assert "chamois" not in outputs.lower(), "the rule declares no CHAMOIS output: a skipped run leaves nothing missing"


# ---------------------------------------------------------------------------------------------
# CLI and Snakemake adapter
# ---------------------------------------------------------------------------------------------


class TestCliAndAdapter:
    def test_parsers(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["chamois", "a.gbk", "b.gbk", "--jobs", "2", "-o", "out.json"])
        assert (args.gbk, args.cpus, args.output) == (["a.gbk", "b.gbk"], 2, "out.json")
        # --cpus is the same option (T100), and left out it is every available CPU.
        assert parser.parse_args(["chamois", "a.gbk", "--cpus", "3"]).cpus == 3
        assert parser.parse_args(["chamois", "a.gbk"]).cpus == available_cpus()
        # Opt-in (T101): off unless --chamois; the removed --skip-chamois is a hidden flag that errors.
        assert parser.parse_args(["chemical-classification", "results/s1", "--chamois"]).chamois is True
        assert parser.parse_args(["chemical-classification", "results/s1"]).chamois is False
        assert parser.parse_args(["chemical-classification", "results/s1", "--skip-chamois"]).skip_chamois_removed is True
        classify_help = next(
            a for a in parser._actions if hasattr(a, "choices") and a.choices and "chemical-classification" in a.choices
        ).choices["chemical-classification"].format_help()
        assert "--chamois" in classify_help and "--skip-chamois" not in classify_help

    def test_standalone_command(self, fake_env, tmp_path: Path, capsys) -> None:
        from funsuite_bgc_np.cli import main

        out = tmp_path / "chamois.json"
        code = main(["chamois", str(GLIOTOXIN), str(TERPENE), "-o", str(out), "--workdir", str(tmp_path / "w"),
                     "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["records_predicted"] == 2 and payload["method"] == METHOD
        assert "5 ChemOnt class(es) at probability >= 0.9" in capsys.readouterr().out

    def test_classify_by_default_neither_gates_nor_runs_chamois(self, tmp_path: Path, monkeypatch) -> None:
        """No --chamois: no pre-flight of CHAMOIS (a missing environment does not matter), no run,
        and the report says it was not requested (T101)."""
        from funsuite_bgc_np.cli import main

        monkeypatch.setenv(CHAMOIS_ENV_VAR, str(tmp_path / "missing-env"))
        sample_dir = _sample(tmp_path)
        code = main(["chemical-classification", str(sample_dir), "--skip-npclassifier", "--skip-classyfire",
                     "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        saved = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert saved["metadata"]["chamois_skipped"] is True
        assert saved["metadata"]["chamois_reason"].startswith("not requested")
        assert not (sample_dir / "chemical_classification" / "chamois").exists()

    def test_classify_with_chamois_runs_it(self, fake_env, tmp_path: Path) -> None:
        from funsuite_bgc_np.cli import main

        fake_env["export_with"](["bgc00001", "bgc00002"])
        sample_dir = _sample(tmp_path)
        code = main(["chemical-classification", str(sample_dir), "--skip-npclassifier", "--skip-classyfire",
                     "--chamois", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        saved = json.loads((sample_dir / "chemical_classification" / "chemical_classification.json").read_text(encoding="utf-8"))
        assert saved["metadata"]["chamois_skipped"] is False and saved["metadata"]["chamois_classified"] == 2
        assert fake_env["args"].exists()

    def test_the_removed_skip_flag_exits_2_and_names_the_replacement(self, tmp_path: Path, capsys) -> None:
        from funsuite_bgc_np.cli import main

        sample_dir = _sample(tmp_path)
        with pytest.raises(SystemExit) as exit_info:
            main(["chemical-classification", str(sample_dir), "--skip-chamois", "--log-dir", str(tmp_path / "logs")])
        assert exit_info.value.code == 2
        err = capsys.readouterr().err
        assert "--skip-chamois was removed" in err and "--chamois" in err
        assert not (sample_dir / "chemical_classification" / "chemical_classification.json").exists()

    def test_classify_asking_for_chamois_without_it_fails_before_any_work(self, tmp_path: Path, monkeypatch) -> None:
        from funsuite_bgc_np.cli import main

        monkeypatch.setenv(CHAMOIS_ENV_VAR, str(tmp_path / "missing-env"))
        sample_dir = _sample(tmp_path)
        with pytest.raises(RuntimeError, match="Tool 'chamois' failed pre-flight"):
            main(["chemical-classification", str(sample_dir), "--skip-npclassifier", "--skip-classyfire",
                  "--chamois", "--log-dir", str(tmp_path / "logs")])
        assert not (sample_dir / "chemical_classification" / "chemical_classification.json").exists()

    def test_adapter_and_config_flag(self) -> None:
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workflow" / "scripts"))
        from adapters.chamois import ChamoisAdapter, chamois_cli_options
        from factory import ToolAdapterFactory

        # Opt-in (T101): only a true `enabled` becomes --chamois; nothing else passes any flag.
        assert chamois_cli_options({"enabled": True}) == ["--chamois"]
        assert chamois_cli_options({"enabled": "yes"}) == ["--chamois"]
        assert chamois_cli_options({"enabled": False}) == chamois_cli_options({"enabled": "no"}) == []
        assert chamois_cli_options({}) == chamois_cli_options(None) == []
        assert isinstance(ToolAdapterFactory.get_adapter("chamois"), ChamoisAdapter)


# ---------------------------------------------------------------------------------------------
# Integration: the real CHAMOIS environment
# ---------------------------------------------------------------------------------------------


def _real_env_or_skip() -> None:
    health = check_chamois_health()
    if not health["ready"]:
        pytest.skip("CHAMOIS is not installed: run 'funsuite setup --tools chamois' (" + "; ".join(health["errors"]) + ")")


@pytest.mark.integration
def test_real_export_of_the_committed_hdf5(tmp_path: Path) -> None:
    """The committed HDF5 file, read by the real environment's anndata, gives the committed export."""
    _real_env_or_skip()
    import subprocess

    out = tmp_path / "export.json"
    subprocess.run(
        [str(chamois_mod.chamois_python()), "-I", "-c", chamois_mod._EXPORT_PROBE, str(HDF5), str(out)],
        check=True,
        timeout=300,
    )
    assert json.loads(out.read_text(encoding="utf-8")) == _export()


@pytest.mark.integration
def test_real_chamois_reproduces_the_fixture(tmp_path: Path) -> None:
    """chamois predict --cds on the two fixture regions gives the committed probabilities."""
    _real_env_or_skip()
    run = run_chamois_predict(_inputs(), tmp_path / "work")
    assert run.version == "0.2.2"
    fresh = json.loads(run.export_json.read_text(encoding="utf-8"))
    committed = _export()
    assert fresh["classes"] == committed["classes"] and fresh["observations"] == committed["observations"]
    for new_row, old_row in zip(fresh["probabilities"], committed["probabilities"], strict=True):
        assert new_row == pytest.approx(old_row, abs=1e-12)
    for key, expected in (("rec00001", 12), ("rec00002", 8)):
        assert len(run.predictions[key].classes) == expected


@pytest.mark.integration
def test_real_shared_region_gives_the_result_of_one_run_per_bgc(tmp_path: Path) -> None:
    """Problem 37 (T101): two BGCs read the gliotoxin region. Chemical Classification stages it once; the real
    CHAMOIS gives both BGCs exactly the classes and probabilities a run that stages every BGC
    (the behaviour before T101) gives them."""
    _real_env_or_skip()
    sample_dir = _shared_region_sample(tmp_path)
    report = _classify(sample_dir, chamois=True)
    by_id = {c.bgc_id: c for c in report.classifications}
    first, shared = by_id["BGC_001_NC_007199.1"].chamois, by_id["BGC_005_NC_007199.1"].chamois
    assert first is not None and shared is not None
    assert report.metadata["chamois"]["records_submitted"] == 2  # gliotoxin (two BGCs) and terpene
    staged = [r.name for r in SeqIO.parse(sample_dir / "chemical_classification" / "chamois" / "chamois_input.gbk", "genbank")]
    assert staged == ["bgc00001", "bgc00002"]

    per_bgc = run_chamois_predict(
        [
            ChamoisInput(key="rec00001", genbank_file=GLIOTOXIN, record=read_genbank_records(GLIOTOXIN)[0]),
            ChamoisInput(key="rec00002", genbank_file=GLIOTOXIN, record=read_genbank_records(GLIOTOXIN)[0]),
        ],
        tmp_path / "per-bgc",
    )
    assert per_bgc.predictions["rec00001"].classes == per_bgc.predictions["rec00002"].classes == first.classes
    assert shared.model_dump() == first.model_dump()
