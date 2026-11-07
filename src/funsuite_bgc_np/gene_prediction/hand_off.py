"""The hand-off from Gene Prediction to BGC Mining (T552, ``docs/gene_prediction.md`` §3).

BGC Mining reads Gene Prediction's annotated GenBank only when a run asks for it (``funsuite bgc-mining --from-gene-prediction``, ``funsuite
consolidate --from-gene-prediction``, Snakemake ``gene_prediction.enabled: true``), and it is **named, never found**: the file is
``<results>/<sample>/gene_prediction/<sample>.gbk`` of the sample, not the first sequence file of a folder
(:func:`~funsuite_bgc_np.consolidation.genome_io.resolve_sample_genome_sources` picks the first match and may fall back to an antiSMASH
directory; neither can ever stand in for Gene Prediction's output). The identity rule of decision 34 then applies to Gene Prediction's genes as to any
input: locus tag, coordinates, gene model and translation.

The mining tools take a genome **folder** (antiSMASH refuses a file: "the antiSMASH input must be a folder"), so they are given Gene Prediction's
folder, ``<results>/<sample>/gene_prediction/``, and read the one GenBank in it; the consolidation is given the GenBank itself. That is
why the folder is checked too: it holds no other GenBank or FASTA file than ``<sample>.gbk``, or a tool that picks a file by name could read
another one (:class:`HandOffRefused` ``other_sequence_files``).

:func:`resolve_hand_off` is the one place that decides whether Gene Prediction's output may be read, and it **refuses a stale one**, naming
``funsuite gene-prediction``:

* the sample has no Gene Prediction report, the report cannot be read, or it belongs to another sample;
* the step ``failed`` (a failed run writes no gene file and its report says so);
* the GenBank is missing, or its sha256 is not the one the report recorded when it wrote it (the file was replaced or edited), or the
  folder holds another GenBank or FASTA file beside it;
* the sample's input file (when the caller knows it) no longer has the sha256 the report recorded as its input: Gene Prediction read another
  file than the one BGC Mining would be told it came from.

**starfish (T569).** When Gene Prediction ran starfish (``funsuite gene-prediction --starfish``) its report holds a ``starfish`` block and the single-genome run directory
``<results>/<sample>/gene_prediction/starfish/``, and BGC Mining then **skips** starfish and reads that run (:attr:`HandOff.starfish`, ``consolidate_sample(starfish_dir=...)``).
The skip needs all three to hold, else :attr:`HandOff.starfish` is ``None`` with :attr:`HandOff.starfish_not_reused` saying why, and BGC Mining runs starfish itself as
before (on Gene Prediction's GenBank): the report's block records the same input as the report (the file's sha256 and the sequence's), and the run's manifest has the
sha256 the block recorded. A starfish record that does not match is never an error here: it is an unreused result.

It reads and writes nothing else. What BGC Mining records of it is :meth:`HandOff.metadata` (``metadata.input_from_step``, and with starfish
``metadata.starfish_from_step``).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..base import extract_sample_name, sample_root_dir
from ..consolidation.genome_io import FASTA_EXTS, GENBANK_EXTS
from ..consolidation.models import GenePredictionReport
from ..results_layout import ResultsLayout, write_path
from ..step_reports import GENE_PREDICTION_DIR, GENE_PREDICTION_REPORT
from .input_guard import check_single_sequence_input
from .runner import safe_file_name

#: ``metadata.input_from_step`` of a BGC Mining report whose input was Gene Prediction's GenBank (absent: BGC Mining read the sample's own input).
INPUT_FROM_STEP = "gene_prediction"
#: The ``method`` of the facts the hand-off records (a FunSuite rule, not an upstream tool's value).
HAND_OFF_METHOD = "funsuite-heuristic:gene-prediction-hand-off"
#: ``metadata.starfish_from_step`` of a BGC Mining report whose starfish captains were read from Gene Prediction's run (absent: starfish ran in BGC Mining, or not at all).
STARFISH_FROM_STEP = "gene_prediction"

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
    """Gene Prediction's output may not be read by BGC Mining; the message names the cause and the command that makes a current one."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class StarfishHandOff:
    """Gene Prediction's starfish run as BGC Mining reads it instead of running starfish: the single-genome run directory (the layout of a BGC Mining run, so the same parser
    reads it), the sha256 of its manifest (checked against the report's block) and what the block counted."""

    directory: Path
    manifest_sha256: str
    captains: int
    families: dict[str, int]
    tool_version: dict[str, str | None]


@dataclass(frozen=True)
class HandOff:
    """Gene Prediction's output as BGC Mining reads it: the folder the mining tools are given, the GenBank the consolidation is given and what is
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
    starfish: StarfishHandOff | None = None
    starfish_not_reused: str | None = None

    def metadata(self) -> dict[str, Any]:
        """The keys a BGC Mining report records when its input was Gene Prediction's GenBank (``metadata`` of the consolidated report): the marker,
        the sha256 of Gene Prediction's report, the sha256 of the original input (as the report recorded it) and whether this run compared that
        input with the sample's own file. With Gene Prediction's starfish run (T569) also ``starfish_from_step`` and the sha256 of its manifest."""
        record: dict[str, Any] = {
            "input_from_step": INPUT_FROM_STEP,
            "gene_prediction_report_sha256": self.report_sha256,
            "original_input_sha256": self.original_input_sha256,
            "original_input_checked": self.original_input_checked,
        }
        if self.starfish is not None:
            record["starfish_from_step"] = STARFISH_FROM_STEP
            record["starfish_run_sha256"] = self.starfish.manifest_sha256
        return record


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_FILE_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hand_off_files(sample_dir: Path, sample: str) -> tuple[Path, Path]:
    """``(GenBank, report)`` of Gene Prediction for ``sample``: ``<sample_dir>/gene_prediction/<sample>.gbk`` and ``.../gene_prediction.json``."""
    layout = ResultsLayout(sample_dir)
    return layout.locate(GENE_PREDICTION_DIR / f"{safe_file_name(sample)}.gbk"), layout.locate(GENE_PREDICTION_REPORT)


def _remedy(sample_dir: Path, sample_input: Path | None) -> str:
    given = str(sample_input) if sample_input is not None else "<the sample's input>"
    return (
        f"Run `funsuite gene-prediction {given} --output-dir {write_path(sample_dir, GENE_PREDICTION_DIR)}` "
        "to make a current one, or drop the request to read Gene Prediction's output"
    )


def resolve_hand_off(sample_dir: Path, *, sample: str | None = None, sample_input: Path | None = None) -> HandOff:
    """Gene Prediction's output for the sample whose results directory is ``sample_dir``, or a :class:`HandOffRefused` naming why it may not be read.

    ``sample`` defaults to the name of ``sample_dir``. ``sample_input`` is the sample's own input (a sample folder holding one sequence
    file, or that file): when given, it is read with Gene Prediction's own input guard and its sha256 must equal the one the report recorded.
    """
    sample_dir = Path(sample_dir).expanduser().resolve()
    sample = sample or extract_sample_name(sample_dir)
    genbank, report_path = hand_off_files(sample_dir, sample)
    remedy = _remedy(sample_dir, sample_input)

    if not report_path.is_file():
        raise HandOffRefused(
            "no_report",
            f"sample {sample} has no Gene Prediction output to read: there is no report at {report_path}. {remedy}.",
        )
    try:
        report = GenePredictionReport.model_validate_json(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # pydantic's ValidationError is a ValueError
        raise HandOffRefused(
            "unreadable_report",
            f"the Gene Prediction report of sample {sample} ({report_path}) cannot be read: {type(exc).__name__}: {str(exc).splitlines()[0]}. {remedy}.",
        ) from exc
    if report.sample_id != safe_file_name(sample):
        raise HandOffRefused(
            "other_sample",
            f"the Gene Prediction report at {report_path} belongs to sample {report.sample_id!r}, not to {sample!r}. {remedy}.",
        )
    if report.step_status is not None and report.step_status.level == "failed":
        raise HandOffRefused(
            "step_failed",
            f"Gene Prediction failed for sample {sample} ({report.step_status.summary}); a failed run writes no gene file. {remedy}.",
        )
    recorded = (report.metadata.get("outputs") or {}).get("genbank") or {}
    if not genbank.is_file():
        raise HandOffRefused(
            "no_genbank",
            f"Gene Prediction left no GenBank for sample {sample}: {genbank} does not exist. {remedy}.",
        )
    genbank_sha256 = file_sha256(genbank)
    if recorded.get("sha256") != genbank_sha256:
        raise HandOffRefused(
            "genbank_changed",
            f"{genbank} is not the file Gene Prediction wrote: its sha256 is {genbank_sha256[:12]}..., the report ({report_path.name}) recorded "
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
            f"by name, so Gene Prediction's folder may hold only its own. Remove the other file(s), or run `funsuite gene-prediction ...` again "
            f"(it removes the files of an earlier run).",
        )

    checked = False
    if sample_input is not None:
        guard = check_single_sequence_input(Path(sample_input), report.max_sequence_bp_used)
        if not guard.accepted:
            raise HandOffRefused(
                "input_refused",
                f"the sample's input {sample_input} is not an input Gene Prediction accepts ({'; '.join(guard.messages())}), so Gene Prediction's output "
                f"for sample {sample} cannot stand for it. {remedy}.",
            )
        if guard.file_sha256 != report.input.file_sha256:
            raise HandOffRefused(
                "input_changed",
                f"the sample's input {guard.sequence_file} (sha256 {str(guard.file_sha256)[:12]}...) is not the file Gene Prediction read for sample "
                f"{sample} (the report recorded sha256 {report.input.file_sha256[:12]}...): its output is stale. {remedy}.",
            )
        checked = True

    starfish, not_reused = starfish_hand_off(report, genbank.parent)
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
        starfish=starfish,
        starfish_not_reused=not_reused,
    )


def starfish_hand_off(report: GenePredictionReport, directory: Path) -> tuple[StarfishHandOff | None, str | None]:
    """``(starfish run, None)`` when BGC Mining may skip starfish and read Gene Prediction's run, else ``(None, why)`` (T569).

    ``directory`` is Gene Prediction's output folder. The report must hold a ``starfish`` block that records the report's own input (the file's sha256 and the sequence's),
    and ``<directory>/starfish/funsuite_starfish_run.json`` must exist with the sha256 the block recorded. Nothing else is checked and nothing is raised: a report
    from a run that did not ask for starfish gives ``(None, "Gene Prediction did not run starfish")``, and BGC Mining then runs it as it always did. Pure but for reading
    the manifest."""
    block = report.starfish
    if block is None:
        return None, "Gene Prediction did not run starfish (no starfish record in its report)"
    if block.input_file_sha256 != report.input.file_sha256 or block.input_sequence_sha256 != report.input.sequence_sha256:
        return None, "the starfish record of Gene Prediction's report is for another input than the report's"
    run_dir = directory / block.run_dir
    manifest = run_dir / "funsuite_starfish_run.json"
    if not manifest.is_file():
        return None, f"Gene Prediction's starfish run directory {run_dir} holds no funsuite_starfish_run.json"
    actual = file_sha256(manifest)
    if actual != block.manifest_sha256:
        return None, f"Gene Prediction's starfish manifest {manifest} is not the file its report recorded (sha256 {actual[:12]}..., the report has {block.manifest_sha256[:12]}...)"
    return StarfishHandOff(
        directory=run_dir,
        manifest_sha256=actual,
        captains=block.captains,
        families=dict(block.families),
        tool_version=dict(block.tool_version),
    ), None


def resolve_for_genome(
    genome: str | Path, output_dir: str | Path, *, sample_name: str | None = None, check_input: bool = True
) -> HandOff:
    """Gene Prediction's output for a genome given to BGC Mining (``funsuite bgc-mining <genome_folder> --output-dir DIR``).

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
