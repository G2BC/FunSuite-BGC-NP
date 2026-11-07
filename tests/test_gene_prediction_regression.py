"""Gene Prediction: regression against recorded outputs (integration tier).

Two goldens, both **detecting a change in the output, never measuring accuracy** (``docs/gene_prediction.md`` section 8: the pack has no accuracy benchmark):

* **The Starbase Starships (T554):** the real ``funsuite gene-prediction`` on SSB000004.1 (19,953 bp), SSB000002.1 (32,787 bp) and SSB000003.1 (39,936 bp), for the default
  strategy ``combined`` and for each single predictor, and for SSB000003.1 also ``combined`` with the host-genome models read from the recorded NCBI responses
  (``tests/fixtures/ncbi/``, ``--use-host-models --offline``). The golden of a run is what it wrote: ``fixtures/gene_prediction/golden/<sample>/<label>/`` (the GFF3 of the
  kept models; for ``combined`` also the GenBank, the proteins and the rejections) and ``golden/GOLDEN.tsv`` (the sha256 of each file, the policy version, the
  thread count and the version, commit and model of every tool that answered). A difference fails with the tool versions that moved first (a version bump is the
  likeliest cause), then the gene lines that changed. The code, the helper and the one command that records the goldens again are in
  ``tests/gene_prediction_golden_kit.py`` (``python tests/gene_prediction_golden_kit.py --record``), which also says how a Starship is found
  (``fixtures/gene_prediction/starships/`` or the directory ``FUNSUITE_STEP0_STARSHIPS`` names).
* **The Af293 fragment (T549 to T557):** the CDS structures of the candidates each predictor proposed on a 60 kb fragment of *Aspergillus fumigatus* Af293
  chromosome 1 (NC_007194.1, 200,001-260,000) in ``fixtures/gene_prediction/real/``: ``python tests/test_gene_prediction_regression.py --record geneml`` (the
  golden of the other predictors stays).

A difference stops the work that caused it: report the counts and let the user decide whether the new output is the right one, then record it again.
The goldens were recorded on macOS arm64 (TensorFlow CPU); the same weights on another platform may differ in the last digit of a score, which neither
golden compares, and in principle in a borderline transcript, which both do (the ``recorded_on`` column says where each Starship golden was made).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gene_prediction_golden_kit as kit  # noqa: E402

from funsuite_bgc_np.gene_prediction.candidates import GeneCandidate, segments_text
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.reporting import TimeLimit

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL = REPO_ROOT / "tests" / "fixtures" / "gene_prediction" / "real"
INPUT = REAL / "af293_chr1_frag60k.fasta"
GOLDEN = {
    "geneml": REAL / "geneml_af293_chr1_frag60k.cds_structures.txt",
    "tiberius": REAL / "tiberius_af293_chr1_frag60k.cds_structures.txt",
    "vipsania": REAL / "vipsania_af293_chr1_frag60k.cds_structures.txt",
    "helixer": REAL / "helixer_af293_chr1_frag60k.cds_structures.txt",
    "annevo": REAL / "annevo_af293_chr1_frag60k.cds_structures.txt",
}
HEADER = "candidate_id\tgene_id\tstrand\tsegments\ttranscript_variant"


def cds_structure_lines(candidates: tuple[GeneCandidate, ...] | list[GeneCandidate]) -> list[str]:
    """One line per candidate, in the predictor's order: what the structure of its CDS is, and nothing that varies with the platform (no score)."""
    return [
        "\t".join(
            [
                c.candidate_id,
                c.gene_id,
                "+" if c.strand == 1 else "-",
                segments_text(c),
                c.attributes.get("transcript_variant", ""),
            ]
        )
        for c in candidates
    ]


def run_predictor(tool: str, out: Path, *, cpus: int = 2):
    """The real predictor on the fixed input, through the runner a strategy uses."""
    from funsuite_bgc_np.gene_prediction.strategies import run_single_predictor_strategy

    guard = check_single_sequence_input(INPUT, 1_192_580)
    assert guard.accepted, guard.messages()
    return run_single_predictor_strategy(tool, guard, out, cpus=cpus, limit=TimeLimit.start("gene_prediction", 30, tool=f"{tool} (regression)"))


def _require_environment(tool: str) -> None:
    variable = f"FUNSUITE_{tool.upper()}_ENV"
    if not os.environ.get(variable):
        pytest.skip(f"{variable} is not set: run `funsuite setup --tools {tool}` and activate the environment afresh")
    from funsuite_bgc_np.setup_tools import check_tool_health

    health = check_tool_health(tool)
    if not health["ready"]:
        pytest.skip(f"{tool} is not ready: {health['errors']}")


@pytest.mark.integration
@pytest.mark.parametrize("tool", sorted(GOLDEN))
def test_the_cds_structures_equal_the_recorded_golden(tool: str, tmp_path: Path) -> None:
    _require_environment(tool)
    result = run_predictor(tool, tmp_path / "out")
    assert result.answered, result.reason
    golden = GOLDEN[tool].read_text(encoding="utf-8").splitlines()
    assert golden[0] == HEADER
    found = cds_structure_lines(result.candidates)
    if found != golden[1:]:
        added = [line for line in found if line not in golden[1:]]
        removed = [line for line in golden[1:] if line not in found]
        ids = lambda lines: sorted({line.split("\t")[1] for line in lines})  # noqa: E731  (the genes whose structure changed)
        pytest.fail(
            f"{tool}: {len(found)} candidates, the golden has {len(golden) - 1}; {len(added)} lines are new and {len(removed)} are gone, "
            f"in {len(set(ids(added)) | set(ids(removed)))} gene(s): {sorted(set(ids(added)) | set(ids(removed)))[:10]}. "
            f"If the new output is the right one, record it again: python tests/test_gene_prediction_regression.py --record {tool}"
        )


def _golden_ids() -> list:
    """The runs of GOLDEN.tsv that are also in GOLDEN_RUNS; a run with no recorded golden fails its own test (never skipped: the fixture is part of the repository)."""
    return [pytest.param(run, id=run.key) for run in kit.GOLDEN_RUNS]


@pytest.mark.integration
@pytest.mark.parametrize("run", _golden_ids())
def test_the_starship_output_equals_the_recorded_golden(run: "kit.GoldenRun", tmp_path: Path) -> None:
    reason = kit.missing_for(run)
    if reason:
        pytest.skip(reason)
    golden = kit.read_golden()
    assert run.key in golden, f"{run.key} has no row in {kit.GOLDEN_TSV}: python tests/gene_prediction_golden_kit.py --record --sample {run.sample} --label {run.label}"
    out = tmp_path / run.sample / run.label
    done = kit.run_gene_prediction(run, out, cpus=int(golden[run.key]["cpus"]))
    assert done.returncode == 0, f"funsuite gene-prediction exited {done.returncode}:\n{done.stdout[-1500:]}\n{done.stderr[-1500:]}"
    problems = kit.compare(run, out, golden_rows=golden)
    assert not problems, "\n".join(problems)


@pytest.mark.integration
def test_step_0_to_bgc_mining_hands_the_genes_over_and_equals_the_recorded_golden(tmp_path: Path) -> None:
    """The real hand-off (T552) on SSB000003.1: Gene Prediction with geneML, then ``funsuite bgc-mining --from-gene-prediction`` (antiSMASH and FunBGCeX). The tools read exactly
    the genes of Gene Prediction (antiSMASH's own GenBank and the consolidation's hold the same CDS as Gene Prediction's GFF3), and the report says what the golden says: the versions
    of the tools, ``input_from_step`` and what the consolidation made of them (the three Starships hold no BGC: they carry cargo, not clusters)."""
    reason = kit.missing_for_mining()
    if reason:
        pytest.skip(reason)
    summary = kit.mining_summary(kit.run_mining(tmp_path))
    golden = kit.read_mining_golden()
    assert summary["genes_equal_step0_antismash_consolidated"] == "true", summary
    assert summary == golden, "\n".join(f"{key}: recorded {golden.get(key)!r}, found {summary.get(key)!r}" for key in summary if summary[key] != golden.get(key))


def record(tool: str) -> None:
    """Record the golden of ``tool`` from a run in the scratch directory named by ``--workdir`` (default: a temporary one)."""
    import tempfile

    if tool not in GOLDEN:
        raise SystemExit(f"no golden for {tool!r}: choose one of {', '.join(sorted(GOLDEN))}")
    with tempfile.TemporaryDirectory() as tmp:
        result = run_predictor(tool, Path(tmp) / "out")
        if not result.answered:
            raise SystemExit(f"{tool} failed: {result.reason}")
        GOLDEN[tool].write_text("\n".join([HEADER, *cds_structure_lines(result.candidates)]) + "\n", encoding="utf-8")
        print(f"recorded {len(result.candidates)} candidates in {GOLDEN[tool]}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--record":
        record(sys.argv[2])
    else:
        raise SystemExit("usage: python tests/test_gene_prediction_regression.py --record <tool>")
