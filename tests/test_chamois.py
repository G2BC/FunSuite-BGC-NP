"""Tests of the CHAMOIS wrapper (T51) and of its place in Step 3.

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
from funsuite_bgc_np.defaults import available_cpus
from funsuite_bgc_np.consolidation.models import (
    METHOD_NOT_COMPUTED,
    ChemicalClassification,
    ConsolidatedBGC,
    MobilomeContext,
    ToolEvidence,
)
from funsuite_bgc_np.setup_tools import check_tool_health, required_tools_for_step
from funsuite_bgc_np.step3_chemical_classifier import Step3ChemicalClassifier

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
    def test_real_output_gives_upstreams_positive_classes(self) -> None:
        version, observations = parse_chamois_export(_export())
        assert version == "0.2.2"
        assert list(observations) == ["rec00001", "rec00002"]
        gliotoxin, terpene = observations["rec00001"], observations["rec00002"]
        assert (gliotoxin["genes"], gliotoxin["length"]) == (32, 100505)
        assert (terpene["genes"], terpene["length"]) == (8, 31585)
        assert gliotoxin["ic"] == pytest.approx(2.9130323135919003)
        assert terpene["ic"] == pytest.approx(0.9954653164624875)
        assert len(gliotoxin["classes"]) == 12 and len(terpene["classes"]) == 8
        by_id = {c.chemont_id: c for c in gliotoxin["classes"]}
        assert by_id["CHEMONTID:0000323"].name == "Organooxygen compounds"
        assert by_id["CHEMONTID:0000323"].probability == pytest.approx(0.9789276732874383)
        assert by_id["CHEMONTID:0000265"].name == "Carboxylic acids and derivatives"
        # Every class above upstream's 0.5 call, and only those, in the model's order.
        raw = _export()
        ids = [c["id"] for c in raw["classes"]]
        for name, row in zip(("rec00001", "rec00002"), raw["probabilities"], strict=True):
            expected = [ids[j] for j, p in enumerate(row) if p > POSITIVE_THRESHOLD]
            assert [c.chemont_id for c in observations[name]["classes"]] == expected
        assert len(ids) == 539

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

    def test_the_call_is_strictly_above_the_threshold(self) -> None:
        data = _export()
        data["probabilities"][0] = [0.5] * len(data["classes"])
        _version, observations = parse_chamois_export(data)
        assert observations["rec00001"]["classes"] == []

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
        assert gliotoxin.method == METHOD and gliotoxin.probability_threshold == 0.5
        assert len(gliotoxin.classes) == 12 and len(run.predictions["rec00002"].classes) == 8
        summary = run.summary()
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

    def test_step3_gates_on_chamois_unless_skipped(self) -> None:
        assert required_tools_for_step(3)[-1] == "chamois"
        assert "chamois" not in required_tools_for_step(3, skip_chamois=True)


# ---------------------------------------------------------------------------------------------
# Step 3: one CHAMOIS run per sample, a separate producer from ClassyFire
# ---------------------------------------------------------------------------------------------


def _consolidated(bgc_id: str, scaffold: str, start: int, end: int, region_id: str | None) -> dict:
    """A Step 1 record: the scaffold, the 1-based span and, when given, the antiSMASH region."""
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
        mobilome=MobilomeContext(is_starship_linked=False),
    ).model_dump(mode="json")


def _sample(tmp_path: Path, *, second_region: bool = False) -> Path:
    """Step 2 report + Step 1 report + antiSMASH regions (spans: ``Orig. start + 1`` .. ``Orig. end``)."""
    sample_dir = tmp_path / "sample"
    (sample_dir / "structures").mkdir(parents=True)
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
    if second_region:
        # The same region again, as antiSMASH would write a second region of the scaffold.
        moved = GLIOTOXIN.read_text(encoding="utf-8").replace(
            "Orig. start :: 9537", "Orig. start :: 499999"
        ).replace("Orig. end   :: 110042", "Orig. end   :: 600000")
        (antismash / "NC_007199.1.region002.gbk").write_text(moved, encoding="utf-8")
        # A BGC inside region002 that no antiSMASH evidence names (e.g. FunBGCeX only).
        bgcs.append(_consolidated("BGC_004_NC_007199.1", "NC_007199.1", 510000, 590000, None))
    predictions = [{"bgc_id": b["consolidated_id"], "consensus_class": b["consensus_class"]} for b in bgcs]
    (sample_dir / "structures" / "step2_predictions.json").write_text(
        json.dumps({"predictions": predictions}), encoding="utf-8"
    )
    (sample_dir / "consolidated" / "fungi_bgc_consolidated.json").write_text(
        json.dumps({"sample_id": "sample", "created_at": "2026-09-29T00:00:00+00:00", "bgcs": bgcs}),
        encoding="utf-8",
    )
    return sample_dir


def _classify(sample_dir: Path, **kwargs):
    return Step3ChemicalClassifier().process_sample(
        sample_dir, skip_bgc_mac=True, skip_npclassifier=True, skip_classyfire=True, **kwargs
    )


class TestStep3:
    def test_every_region_in_one_run_and_every_miss_recorded(self, fake_env, tmp_path: Path) -> None:
        fake_env["export_with"](["bgc00001", "bgc00002"])
        sample_dir = _sample(tmp_path)
        report = _classify(sample_dir)
        gliotoxin, terpene, orphan = report.classifications
        assert gliotoxin.chamois is not None and terpene.chamois is not None
        assert gliotoxin.chamois.genbank_file == GLIOTOXIN.name and len(gliotoxin.chamois.classes) == 12
        assert terpene.chamois.record_name == "KV441386" and len(terpene.chamois.classes) == 8
        assert gliotoxin.metadata["provenance"]["chamois"] == METHOD
        # A separate producer: CHAMOIS never fills ClassyFire's fields.
        assert gliotoxin.classyfire_kingdom is None and gliotoxin.classyfire_superclass is None
        assert gliotoxin.metadata["provenance"]["classyfire"] == METHOD_NOT_COMPUTED
        assert orphan.chamois is None and orphan.metadata["provenance"]["chamois"] == METHOD_NOT_COMPUTED
        meta = report.metadata
        assert meta["chamois_classified"] == 2 and meta["chamois_skipped"] is False
        assert [w["bgc_id"] for w in meta["chamois_warnings"]] == ["BGC_003_NC_000000.1"]
        assert meta["chamois"]["method"] == METHOD and meta["chamois"]["records_predicted"] == 2
        workdir = sample_dir / "classification" / "chamois"
        assert (workdir / "chamois_input.gbk").is_file() and (workdir / "chamois_predictions.json").is_file()
        # The JSON record round-trips through the contract.
        saved = json.loads((sample_dir / "classification" / "step3_classification.json").read_text(encoding="utf-8"))
        assert ChemicalClassification.model_validate(saved["classifications"][0]).chamois == gliotoxin.chamois
        with open(sample_dir / "classification" / "chemical_classification.tsv", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh, delimiter="\t"))
        assert rows[0]["chamois_classes"].startswith("CHEMONTID:0000264 Organic acids and derivatives (0.813)")
        assert rows[0]["chamois_classes"].count("; ") == 11
        assert rows[2]["chamois_classes"] == "N/A"

    def test_skip_runs_nothing(self, fake_env, tmp_path: Path) -> None:
        sample_dir = _sample(tmp_path)
        report = _classify(sample_dir, skip_chamois=True)
        assert all(c.chamois is None for c in report.classifications)
        assert all(c.metadata["provenance"]["chamois"] == METHOD_NOT_COMPUTED for c in report.classifications)
        assert report.metadata["chamois_skipped"] is True and report.metadata["chamois"] is None
        assert not fake_env["args"].exists()

    def test_a_host_without_chamois_is_recorded_not_skipped(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setenv(CHAMOIS_ENV_VAR, str(tmp_path / "missing-env"))
        report = _classify(_sample(tmp_path))
        warnings = report.metadata["chamois_warnings"]
        assert len(warnings) == 1 and warnings[0]["message"].startswith("CHAMOIS not run:")
        assert all(c.chamois is None for c in report.classifications)

    def test_a_failed_run_is_recorded(self, fake_env, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setenv("FAKE_CHAMOIS_EXIT", "2")
        report = _classify(_sample(tmp_path))
        assert any("CHAMOIS run failed" in w["message"] for w in report.metadata["chamois_warnings"])
        assert report.metadata["chamois_classified"] == 0

    def test_each_bgc_of_a_multi_region_scaffold_gets_its_own_region(self, fake_env, tmp_path: Path) -> None:
        """The scaffold-wide glob handed every BGC of a scaffold its first region (T51 refused
        it); each BGC now gets the region its coordinates fall in (T102)."""
        fake_env["export_with"](["bgc00001", "bgc00004"])  # rows for BGC_001 and BGC_004
        sample_dir = _sample(tmp_path, second_region=True)
        report = _classify(sample_dir)
        by_id = {c.bgc_id: c for c in report.classifications}
        first, second = by_id["BGC_001_NC_007199.1"], by_id["BGC_004_NC_007199.1"]
        assert first.chamois.genbank_file == "NC_007199.1.region001.gbk"
        assert second.chamois.genbank_file == "NC_007199.1.region002.gbk"
        assert second.metadata["region_genbank_file"] == "antismash/NC_007199.1.region002.gbk"
        assert by_id["BGC_003_NC_000000.1"].metadata["region_genbank_file"] is None
        staged = [r.description for r in SeqIO.parse(sample_dir / "classification" / "chamois" / "chamois_input.gbk", "genbank")]
        assert len(staged) == 3  # BGC_001, the terpene, BGC_004; the orphan has no region
        warnings = {w["bgc_id"]: w["message"] for w in report.metadata["chamois_warnings"]}
        assert warnings["BGC_002_KV441386.1"] == "the CHAMOIS output has no row for this record"
        assert "no antiSMASH region file of scaffold NC_000000.1" in warnings["BGC_003_NC_000000.1"]
        assert "it has no antiSMASH evidence" in warnings["BGC_003_NC_000000.1"]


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
        assert parser.parse_args(["classify", "results/s1", "--skip-chamois"]).skip_chamois is True
        assert parser.parse_args(["classify", "results/s1"]).skip_chamois is False

    def test_standalone_command(self, fake_env, tmp_path: Path, capsys) -> None:
        from funsuite_bgc_np.cli import main

        out = tmp_path / "chamois.json"
        code = main(["chamois", str(GLIOTOXIN), str(TERPENE), "-o", str(out), "--workdir", str(tmp_path / "w"),
                     "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["records_predicted"] == 2 and payload["method"] == METHOD
        assert "12 ChemOnt class(es)" in capsys.readouterr().out

    def test_classify_skips_the_gate_and_the_run(self, tmp_path: Path) -> None:
        from funsuite_bgc_np.cli import main

        sample_dir = _sample(tmp_path)
        code = main(["classify", str(sample_dir), "--skip-bgc-mac", "--skip-npclassifier", "--skip-classyfire",
                     "--skip-chamois", "--log-dir", str(tmp_path / "logs")])
        assert code in (0, None)
        saved = json.loads((sample_dir / "classification" / "step3_classification.json").read_text(encoding="utf-8"))
        assert saved["metadata"]["chamois_skipped"] is True

    def test_classify_without_chamois_fails_before_any_work(self, tmp_path: Path, monkeypatch) -> None:
        from funsuite_bgc_np.cli import main

        monkeypatch.setenv(CHAMOIS_ENV_VAR, str(tmp_path / "missing-env"))
        sample_dir = _sample(tmp_path)
        with pytest.raises(RuntimeError, match="Tool 'chamois' failed pre-flight"):
            main(["classify", str(sample_dir), "--skip-bgc-mac", "--skip-npclassifier", "--skip-classyfire",
                  "--log-dir", str(tmp_path / "logs")])
        assert not (sample_dir / "classification" / "step3_classification.json").exists()

    def test_adapter_and_config_flag(self) -> None:
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workflow" / "scripts"))
        from adapters.chamois import ChamoisAdapter, chamois_cli_options
        from factory import ToolAdapterFactory

        assert chamois_cli_options({"enabled": False}) == ["--skip-chamois"]
        assert chamois_cli_options({"enabled": "no"}) == ["--skip-chamois"]
        assert chamois_cli_options({}) == chamois_cli_options({"enabled": True}) == []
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
