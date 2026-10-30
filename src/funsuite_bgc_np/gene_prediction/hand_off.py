"""The hand-off from Step 0 to BGC Mining (T552, ``docs/gene_prediction.md`` §3).

BGC Mining reads Step 0's annotated GenBank only when a run asks for it (``funsuite bgc-mining --from-gene-prediction``, ``funsuite
consolidate --from-gene-prediction``, Snakemake ``gene_prediction.enabled: true``), and it is **named, never found**: the file is
``<results>/<sample>/gene_prediction/<sample>.gbk`` of the sample, not the first sequence file of a folder
(:func:`~funsuite_bgc_np.consolidation.genome_io.resolve_sample_genome_sources` picks the first match and may fall back to an antiSMASH
directory; neither can ever stand in for Step 0's output). The identity rule of decision 34 then applies to Step 0's genes as to any
input: locus tag, coordinates, gene model and translation.

The mining tools take a genome **folder** (antiSMASH refuses a file: "the antiSMASH input must be a folder"), so they are given Step 0's
folder, ``<results>/<sample>/gene_prediction/``, and read the one GenBank in it; the consolidation is given the GenBank itself. That is
why the folder is checked too: it holds no other GenBank or FASTA file than ``<sample>.gbk``, or a tool that picks a file by name could read
another one (:class:`HandOffRefused` ``other_sequence_files``).

:func:`resolve_hand_off` is the one place that decides whether Step 0's output may be read, and it **refuses a stale one**, naming
``funsuite gene-prediction``:

* the sample has no Step 0 report, the report cannot be read, or it belongs to another sample;
* the step ``failed`` (a failed run writes no gene file and its report says so);
* the GenBank is missing, or its sha256 is not the one the report recorded when it wrote it (the file was replaced or edited), or the
  folder holds another GenBank or FASTA file beside it;
* the sample's input file (when the caller knows it) no longer has the sha256 the report recorded as its input: Step 0 read another
  file than the one BGC Mining would be told it came from.

It reads and writes nothing else. What BGC Mining records of it is :meth:`HandOff.metadata` (``metadata.input_from_step``).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..base import extract_sample_name, sample_root_dir
from ..consolidation.genome_io import FASTA_EXTS, GENBANK_EXTS
from ..consolidation.models import GenePredictionReport
from ..step_reports import GENE_PREDICTION_DIR, GENE_PREDICTION_REPORT
from .input_guard import check_single_sequence_input
from .runner import safe_file_name

#: ``metadata.input_from_step`` of a BGC Mining report whose input was Step 0's GenBank (absent: BGC Mining read the sample's own input).
INPUT_FROM_STEP = "gene_prediction"
#: The ``method`` of the facts the hand-off records (a FunSuite rule, not an upstream tool's value).
HAND_OFF_METHOD = "funsuite-heuristic:gene-prediction-hand-off"

#: The codes of :attr:`HandOffRefused.code`, one per rule.
REFUSAL_CODES = (
    "no_report",
    "unreadable_report",
    "other_sample",
    "step_failed",
    "no_genbank",
    "genbank_changed",
    "other_sequence_files",
    "input_refused",
    "input_changed",
)

_FILE_CHUNK = 1 << 20


class HandOffRefused(ValueError):
    """Step 0's output may not be read by BGC Mining; the message names the cause and the command that makes a current one."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class HandOff:
    """Step 0's output as BGC Mining reads it: the folder the mining tools are given, the GenBank the consolidation is given and what is
    recorded of where it came from.

    ``original_input_checked`` says whether the sample's input file was compared with the report's recorded input at this run
    (``resolve_hand_off(sample_input=...)``); ``funsuite consolidate`` run without ``--sample-input`` does not know that file.
    """

    sample: str
    directory: Path
    genbank: Path
    report_path: Path
    report_sha256: str
    genbank_sha256: str
    original_input_sha256: str
    original_input_checked: bool
    strategy: str
    gene_count: int

    def metadata(self) -> dict[str, Any]:
        """The keys a BGC Mining report records when its input was Step 0's GenBank (``metadata`` of the consolidated report): the marker,
        the sha256 of Step 0's report, the sha256 of the original input (as the report recorded it) and whether this run compared that
        input with the sample's own file."""
        return {
            "input_from_step": INPUT_FROM_STEP,
            "gene_prediction_report_sha256": self.report_sha256,
            "original_input_sha256": self.original_input_sha256,
            "original_input_checked": self.original_input_checked,
        }


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_FILE_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hand_off_files(sample_dir: Path, sample: str) -> tuple[Path, Path]:
    """``(GenBank, report)`` of Step 0 for ``sample``: ``<sample_dir>/gene_prediction/<sample>.gbk`` and ``.../gene_prediction.json``."""
    return sample_dir / GENE_PREDICTION_DIR / f"{safe_file_name(sample)}.gbk", sample_dir / GENE_PREDICTION_REPORT


def _remedy(sample_dir: Path, sample_input: Path | None) -> str:
    given = str(sample_input) if sample_input is not None else "<the sample's input>"
    return (
        f"Run `funsuite gene-prediction {given} --output-dir {sample_dir / GENE_PREDICTION_DIR}` "
        "(Step 0) to make a current one, or drop the request to read Step 0's output"
    )


def resolve_hand_off(sample_dir: Path, *, sample: str | None = None, sample_input: Path | None = None) -> HandOff:
    """Step 0's output for the sample whose results directory is ``sample_dir``, or a :class:`HandOffRefused` naming why it may not be read.

    ``sample`` defaults to the name of ``sample_dir``. ``sample_input`` is the sample's own input (a sample folder holding one sequence
    file, or that file): when given, it is read with Step 0's own input guard and its sha256 must equal the one the report recorded.
    """
    sample_dir = Path(sample_dir).expanduser().resolve()
    sample = sample or extract_sample_name(sample_dir)
    genbank, report_path = hand_off_files(sample_dir, sample)
    remedy = _remedy(sample_dir, sample_input)

    if not report_path.is_file():
        raise HandOffRefused(
            "no_report",
            f"sample {sample} has no Step 0 output to read: there is no report at {report_path}. {remedy}.",
        )
    try:
        report = GenePredictionReport.model_validate_json(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # pydantic's ValidationError is a ValueError
        raise HandOffRefused(
            "unreadable_report",
            f"the Step 0 report of sample {sample} ({report_path}) cannot be read: {type(exc).__name__}: {str(exc).splitlines()[0]}. {remedy}.",
        ) from exc
    if report.sample_id != safe_file_name(sample):
        raise HandOffRefused(
            "other_sample",
            f"the Step 0 report at {report_path} belongs to sample {report.sample_id!r}, not to {sample!r}. {remedy}.",
        )
    if report.step_status is not None and report.step_status.level == "failed":
        raise HandOffRefused(
            "step_failed",
            f"Step 0 failed for sample {sample} ({report.step_status.summary}); a failed run writes no gene file. {remedy}.",
        )
    recorded = (report.metadata.get("outputs") or {}).get("genbank") or {}
    if not genbank.is_file():
        raise HandOffRefused(
            "no_genbank",
            f"Step 0 left no GenBank for sample {sample}: {genbank} does not exist. {remedy}.",
        )
    genbank_sha256 = file_sha256(genbank)
    if recorded.get("sha256") != genbank_sha256:
        raise HandOffRefused(
            "genbank_changed",
            f"{genbank} is not the file Step 0 wrote: its sha256 is {genbank_sha256[:12]}..., the report ({report_path.name}) recorded "
            f"{str(recorded.get('sha256'))[:12]}... for it. {remedy}.",
        )

    others = sorted(
        item.name
        for item in genbank.parent.iterdir()
        if item.is_file() and item != genbank and item.suffix.lower() in (*GENBANK_EXTS, *FASTA_EXTS)
    )
    if others:
        raise HandOffRefused(
            "other_sequence_files",
            f"{genbank.parent} holds {', '.join(others)} beside {genbank.name}: the mining tools take the folder and pick a GenBank or FASTA file "
            f"by name, so Step 0's folder may hold only its own. Remove the other file(s), or run `funsuite gene-prediction ...` again "
            f"(it removes the files of an earlier run).",
        )

    checked = False
    if sample_input is not None:
        guard = check_single_sequence_input(Path(sample_input), report.max_sequence_bp_used)
        if not guard.accepted:
            raise HandOffRefused(
                "input_refused",
                f"the sample's input {sample_input} is not an input Step 0 accepts ({'; '.join(guard.messages())}), so Step 0's output "
                f"for sample {sample} cannot stand for it. {remedy}.",
            )
        if guard.file_sha256 != report.input.file_sha256:
            raise HandOffRefused(
                "input_changed",
                f"the sample's input {guard.sequence_file} (sha256 {str(guard.file_sha256)[:12]}...) is not the file Step 0 read for sample "
                f"{sample} (the report recorded sha256 {report.input.file_sha256[:12]}...): its output is stale. {remedy}.",
            )
        checked = True

    return HandOff(
        sample=sample,
        directory=genbank.parent,
        genbank=genbank,
        report_path=report_path,
        report_sha256=file_sha256(report_path),
        genbank_sha256=genbank_sha256,
        original_input_sha256=report.input.file_sha256,
        original_input_checked=checked,
        strategy=report.strategy,
        gene_count=len(report.genes),
    )


def resolve_for_genome(
    genome: str | Path, output_dir: str | Path, *, sample_name: str | None = None, check_input: bool = True
) -> HandOff:
    """Step 0's output for a genome given to BGC Mining (``funsuite bgc-mining <genome_folder> --output-dir DIR``).

    The sample is ``sample_name`` or the name BGC Mining gives the genome (:func:`~funsuite_bgc_np.base.extract_sample_name`), its results
    directory ``<output_dir>/<sample>`` (:func:`~funsuite_bgc_np.base.sample_root_dir`), and with ``check_input`` the genome itself is the
    sample's input the report must record.
    """
    sample = sample_name or extract_sample_name(genome)
    return resolve_hand_off(
        sample_root_dir(output_dir, sample),
        sample=sample,
        sample_input=Path(genome).expanduser() if check_input else None,
    )
