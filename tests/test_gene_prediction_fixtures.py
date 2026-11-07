"""The committed fixtures of Gene Prediction's regression (T554) are what their README says they are (unit tier: no tool runs).

The Starbase Starships of ``fixtures/gene_prediction/starships/``, the golden outputs of ``fixtures/gene_prediction/golden/`` with their ``GOLDEN.tsv`` and the
recorded NCBI responses of ``fixtures/ncbi/`` are data of the repository: a file that changed, a golden with no row, a row with no file or a Starship whose
sequence is not the one Starbase hashed fails here, before an integration test would run a predictor on the wrong input. ``scripts/make_lesion_fixtures.py`` is
deterministic and its output is what the README records. The comparison itself (``gene_prediction_golden_kit.difference``) is tested on records made by hand.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gene_prediction_golden_kit as kit  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
README = REPO_ROOT / "tests" / "fixtures" / "gene_prediction" / "README.md"
STARSHIPS = REPO_ROOT / "tests" / "fixtures" / "gene_prediction" / "starships"
LENGTHS = {"SSB000004.1": 19_953, "SSB000002.1": 32_787, "SSB000003.1": 39_936}


def _load_lesion_script():
    spec = importlib.util.spec_from_file_location("make_lesion_fixtures", REPO_ROOT / "scripts" / "make_lesion_fixtures.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["make_lesion_fixtures"] = module
    spec.loader.exec_module(module)
    return module


def _readme_sha256(name: str) -> str:
    """The sha256 the README records for a file: the 64 hex digits on the table row that names it."""
    for line in README.read_text(encoding="utf-8").splitlines():
        if f"`{name}`" in line and (found := re.search(r"\b[0-9a-f]{64}\b", line)):
            return found.group(0)
    raise AssertionError(f"{README} records no sha256 for {name}")


def _genbank_sequence(path: Path) -> str:
    in_origin, bases = False, []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("ORIGIN"):
            in_origin = True
        elif line.startswith("//"):
            break
        elif in_origin:
            bases.append("".join(ch for ch in line if ch.isalpha()))
    return "".join(bases)


class TestTheStarships:
    @pytest.mark.parametrize("sample", sorted(LENGTHS))
    def test_the_file_is_the_one_the_readme_hashes(self, sample):
        path = STARSHIPS / f"{sample}.gbk"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == _readme_sha256(f"{sample}.gbk")

    @pytest.mark.parametrize("sample", sorted(LENGTHS))
    def test_the_sequence_is_the_one_starbase_hashed_when_it_exported_it(self, sample):
        """The export's own ``Sequence-SHA256`` (of the upper-case sequence) and ``Sequence-Length``: a corrupted copy cannot pass."""
        path = STARSHIPS / f"{sample}.gbk"
        text = path.read_text(encoding="utf-8")
        recorded = re.search(r"Sequence-SHA256\s*::\s*([0-9a-f]{64})", re.sub(r"\n\s+", " ", text)).group(1)
        sequence = _genbank_sequence(path).upper()
        assert len(sequence) == LENGTHS[sample]
        assert hashlib.sha256(sequence.encode()).hexdigest() == recorded

    @pytest.mark.parametrize("sample", sorted(LENGTHS))
    def test_a_starship_is_one_record_with_only_a_source_feature(self, sample):
        text = (STARSHIPS / f"{sample}.gbk").read_text(encoding="utf-8")
        assert text.count("\nLOCUS") + text.startswith("LOCUS") == 1
        features = re.findall(r"^ {5}(\S+)\s", text.split("\nORIGIN")[0], flags=re.M)
        assert features == ["source"]

    def test_the_directory_variable_names_where_the_starships_are(self, monkeypatch, tmp_path):
        assert kit.starship_file("SSB000004.1") == STARSHIPS / "SSB000004.1.gbk"
        (tmp_path / "SSB000004.1").mkdir()
        elsewhere = tmp_path / "SSB000004.1" / "SSB000004.1.gbk"
        elsewhere.write_text("LOCUS x\n", encoding="utf-8")
        monkeypatch.setenv(kit.STARSHIP_VARIABLE, str(tmp_path))
        assert kit.starship_file("SSB000004.1") == elsewhere
        with pytest.raises(FileNotFoundError, match=kit.STARSHIP_VARIABLE):
            kit.starship_file("SSB000002.1")


class TestTheGoldens:
    def test_every_run_has_its_row_and_its_files(self):
        rows = kit.read_golden()
        assert set(rows) == {run.key for run in kit.GOLDEN_RUNS}
        for run in kit.GOLDEN_RUNS:
            for name in run.files:
                assert (run.golden_dir / name.format(sample=run.sample)).is_file(), f"{run.key}: {name}"

    def test_the_hashes_of_the_rows_are_those_of_the_committed_files(self):
        rows = kit.read_golden()
        columns = {"{sample}.gff3": "gff3_sha256", "{sample}.gbk": "gbk_sha256", "{sample}.faa": "faa_sha256", "rejected_models.tsv": "rejected_sha256"}
        for run in kit.GOLDEN_RUNS:
            for name, column in columns.items():
                if name in run.files:  # a file that is not committed keeps the hash its run wrote, which only the integration test reads
                    committed = (run.golden_dir / name.format(sample=run.sample)).read_bytes()
                    assert hashlib.sha256(committed).hexdigest() == rows[run.key][column], f"{run.key}: {name}"

    def test_the_gene_count_is_the_number_of_gene_lines_of_the_gff3(self):
        rows = kit.read_golden()
        for run in kit.GOLDEN_RUNS:
            gff3 = (run.golden_dir / f"{run.sample}.gff3").read_text(encoding="utf-8")
            assert len(kit.gene_lines(gff3)) == int(rows[run.key]["genes"]), run.key
            assert f"##sequence-region {run.sample} 1 {LENGTHS[run.sample]}" in gff3

    def test_every_run_records_the_tools_that_answered_and_one_policy_version(self):
        rows = kit.read_golden()
        assert len({row["policy_version"] for row in rows.values()}) == 1, "the goldens were recorded under more than one Gene Prediction policy version"
        for run in kit.GOLDEN_RUNS:
            versions = kit.tool_versions(rows[run.key])
            expected = {run.strategy} if run.strategy != "combined" else {*kit.PREDICTORS, "metaeuk", "miniprot", "tsebra"}
            assert expected <= set(versions), (run.key, versions)
            assert rows[run.key]["cpus"] == str(kit.CPUS)

    def test_the_host_model_run_reads_only_the_recorded_responses(self):
        run = next(r for r in kit.GOLDEN_RUNS if r.label == "combined_host_models")
        assert run.uses_recorded_ncbi_responses and "--offline" in run.extra_args and run.sample == "SSB000003.1"
        assert (kit.NCBI_RESPONSES / "datasets" / "dataset_report" / "GCF_001890105.1.json").is_file()

    def test_a_kept_model_of_the_golden_is_a_complete_cds(self):
        """Every golden gene's CDS parts add up to whole codons (a frameshifted model could never have been kept) and their phases follow from the parts' lengths."""
        for run in kit.GOLDEN_RUNS:
            gff3 = (run.golden_dir / f"{run.sample}.gff3").read_text(encoding="utf-8")
            cut = {m.group(1) for m in re.finditer(r"locus_tag=([^;\n]+)[^\n]*partial=true", gff3)}
            parts: dict[str, list[tuple[int, int, str, str]]] = {}
            for line in gff3.splitlines():
                fields = line.split("\t")
                if len(fields) == 9 and fields[2] == "CDS":
                    tag = re.search(r"locus_tag=([^;]+)", fields[8]).group(1)
                    parts.setdefault(tag, []).append((int(fields[3]), int(fields[4]), fields[6], fields[7]))
            for tag, cds in parts.items():
                ordered = sorted(cds, reverse=cds[0][2] == "-")
                total = 0
                for start, end, _, phase in ordered:
                    assert int(phase) == (3 - total % 3) % 3, (run.key, tag, "phase")
                    total += end - start + 1
                assert tag in cut or total % 3 == 0, (run.key, tag, total)


class TestTheMiningGolden:
    def test_the_tools_read_the_genes_of_step_0_and_the_numbers_are_consistent(self):
        golden = kit.read_mining_golden()
        step0 = kit.MINING_STEP0
        gff3 = (step0.golden_dir / f"{step0.sample}.gff3").read_text(encoding="utf-8")
        assert golden["sample"] == step0.sample and golden["step0_strategy"] == step0.strategy
        assert golden["genes_equal_step0_antismash_consolidated"] == "true"
        assert golden["genes_from_step0"] == golden["genes_read_by_antismash"] == golden["genes_in_consolidated_genbank"] == str(len(kit.gene_lines(gff3)))
        assert golden["genes_sha256"] == hashlib.sha256("\n".join(kit._cds_lines_gff3(step0.golden_dir / f"{step0.sample}.gff3")).encode()).hexdigest()
        assert golden["input_from_step"] == "gene_prediction" and golden["step_status"] == "complete"
        # T589: no tool calls a BGC on SSB000003.1, so the whole Gene Prediction sequence is one BGC
        assert golden["total_consolidated_bgcs"] == "1" and golden["total_raw_predictions"] == "0" and set(golden["tools"].split(",")) >= {"antismash@8.0.4", "funbgcex@1.0.1"}


class TestTheDifferenceReport:
    def _row(self, **changes):
        row = {column: "" for column in kit.COLUMNS}
        row.update(sample="SSB000004.1", label="geneml", strategy="geneml", cpus="4", policy_version="1.12.0", genes="2", tools="geneml@1.3.2#3026e27c:a9d45118", evidence="", recorded_on="Darwin-arm64")
        row.update(changes)
        return row

    def test_a_version_bump_is_the_first_line_of_the_report(self, tmp_path):
        run = kit.GoldenRun("SSB000004.1", "geneml", "geneml")
        found = tmp_path / "found.gff3"
        found.write_text((run.golden_dir / "SSB000004.1.gff3").read_text(encoding="utf-8").replace("\n", "\n", 1), encoding="utf-8")
        report = kit.difference(run, self._row(), self._row(tools="geneml@1.4.0#deadbeef:a9d45118"), found)
        assert "geneml: 1.3.2#3026e27c:a9d45118 -> 1.4.0#deadbeef:a9d45118" in report or "geneml: 1.3.2 -> 1.4.0" in report
        assert "record it again" in report

    def test_a_changed_gene_is_listed_with_its_span(self, tmp_path):
        run = kit.GoldenRun("SSB000004.1", "geneml", "geneml")
        recorded = (run.golden_dir / "SSB000004.1.gff3").read_text(encoding="utf-8").splitlines()
        first_cds = next(i for i, line in enumerate(recorded) if "\tCDS\t" in line)
        fields = recorded[first_cds].split("\t")
        fields[3] = str(int(fields[3]) + 3)
        recorded[first_cds] = "\t".join(fields)
        found = tmp_path / "found.gff3"
        found.write_text("\n".join(recorded) + "\n", encoding="utf-8")
        report = kit.difference(run, self._row(), self._row(), found)
        assert "gene line(s) differ" in report and "\n-SSB000004.1_g" in report and "\n+SSB000004.1_g" in report
        assert "tool versions: the same as recorded" in report


class TestTheLesionScript:
    def test_the_copies_are_the_ones_the_readme_records(self, tmp_path):
        script = _load_lesion_script()
        summary = script.write_lesions(tmp_path)
        for name, info in summary["lesions"].items():
            assert info["file_sha256"] == _readme_sha256(f"lesion_{name}"), name

    def test_each_lesion_is_one_base_and_destroys_what_it_says(self, tmp_path):
        script = _load_lesion_script()
        record_id, original = script.read_sequence(script.DEFAULT_GENBANK)
        parts, strand = script.read_cds(script.DEFAULT_GFF3, script.DEFAULT_LOCUS_TAG)
        lesions = script.make_lesions(original, parts, strand)
        assert len(lesions["del1"]["sequence"]) == len(original) - 1
        assert len(lesions["ins1"]["sequence"]) == len(original) + 1
        stop = lesions["stop"]["sequence"]
        assert len(stop) == len(original) and sum(a != b for a, b in zip(original, stop, strict=True)) == 1

        def protein(sequence: str, shift_after: int = 0) -> str:
            positions = script.transcript_positions(parts, strand)
            bases = "".join(script.coding_base(sequence, p, strand) for p in positions)
            from Bio.Seq import Seq

            return str(Seq(bases).translate(table=1))

        reference = protein(original)
        assert "*" not in reference[:-1] and reference.endswith("*")
        assert protein(stop).index("*") < len(reference) - 1, "the RIP-type change makes an in-frame stop inside the gene"
        assert script.RIP_CODONS  # CAA, CAG and CGA are the codons a C to T change turns into a stop

    def test_the_output_is_deterministic(self, tmp_path):
        script = _load_lesion_script()
        first = script.write_lesions(tmp_path / "a")
        second = script.write_lesions(tmp_path / "b")
        assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
