"""Step 0 · Gene Prediction: regression of the predictors' CDS structures against recorded outputs (T549 geneML, T550 Tiberius, T555 Vipsania, T556 Helixer, T557 ANNEVO; integration tier).

The test runs the real predictor in its helper environment (``FUNSUITE_GENEML_ENV``, ``FUNSUITE_TIBERIUS_ENV``, ``FUNSUITE_VIPSANIA_ENV``, ``FUNSUITE_HELIXER_ENV``, ``FUNSUITE_ANNEVO_ENV``) on a small fixed input and compares
the CDS structures of the candidates it proposed (candidate id, gene id, strand, the CDS parts with their GFF3 phases, the transcript variant)
with the golden file recorded from the same predictor at the pinned version. **It detects a change in the output; it does not measure accuracy**
(``docs/gene_prediction.md`` §8: the pack has no accuracy benchmark).

T554 will build the pack's own fixtures (Starships exported by Starbase, recorded NCBI responses, golden outputs); until it does, the input is a
60 kb fragment of *Aspergillus fumigatus* Af293 chromosome 1 (NC_007194.1, positions 200,001-260,000) in ``fixtures/gene_prediction/real/``, and a golden
file is recorded for each predictor that has a runner. A difference stops the work that caused it: report the counts per record and let the user
decide whether the new output is the right one, then record it again with ``python tests/test_gene_prediction_regression.py --record geneml``
(the golden of the other predictors stays).

The goldens were recorded on macOS arm64 (TensorFlow CPU); the same weights on another platform may differ in the last digit of a score, which
this file does not compare, and in principle in a borderline transcript, which it does.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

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
