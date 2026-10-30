"""The log of a bricks2marble-based predictor: what Tiberius (T550) and Vipsania (T555) both write (``docs/gene_prediction.md`` §4.3, §4.4).

Tiberius and Vipsania annotate through the same function of the library bricks2marble 0.1.3, ``bricks2marble.tools.annotate_genome``
(``tools/annotate.py``), which writes a log beside the first output file (``<stem>.log``): a block of settings (``> key: value`` lines,
the caller's own settings last), one block per group of sequences (``==Group N==``, ``> chunk length: N``) and a ``Finished`` banner with
the totals. This module reads that log. The facts it holds decide whether a run can be accounted for (the chunk length the sequence was
predicted at, the genes the tool counted, the sequences it annotated), so a log that is not that of a finished run is a
:class:`~funsuite_bgc_np.gene_prediction.runner.PredictorError`: the output of a run FunSuite cannot account for is never used.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .runner import PredictorError

_CONFIG_LINE = re.compile(r"^> ([A-Za-z ][A-Za-z ()-]*?): (.*)$")
_FINISHED = re.compile(r"^\|\s+Finished\s+\|\s*$", re.MULTILINE)
_GROUP_CHUNK = re.compile(r"^==+Group \d+==+$")
_COUNT = re.compile(r"^([0-9,]+)(?: \(([0-9,]+) nt\))?$")


@dataclass(frozen=True)
class Bricks2MarbleLog:
    """What a bricks2marble-based predictor's own log says about a run: the settings it used and the counts it reports.

    ``maximal_chunk_length`` (``> maximal chunk length``, the ``T_max`` of ``annotate_genome``) and ``chunk_length`` (``> chunk length`` in the
    settings; Tiberius only) are the length of the sub-sequences the network reads; ``clamped_chunk_length`` is the length Tiberius clamped to
    (``None`` for Vipsania, which does not clamp). ``group_chunk_lengths`` are the lengths ``annotate_genome`` chose for each group of sequences
    (at most the maximal one; a sequence of at least a tenth of it is padded to the maximal one). ``genes_predicted`` and
    ``genes_after_postprocessing`` are its totals, ``annotated_sequences`` and ``annotated_nt`` what it read (``0`` for a sequence under its
    minimum size). ``batch_size`` is Tiberius' ``> batch size`` or Vipsania's ``> batch size for maximal chunk length``.
    """

    maximal_chunk_length: int | None
    chunk_length: int | None
    clamped_chunk_length: int | None
    batch_size: int | None
    minimum_sequence_length: int | None
    softmasking: str | None
    hmm_parallel_factor: int | None
    group_chunk_lengths: tuple[int, ...]
    genes_predicted: int | None
    genes_after_postprocessing: int | None
    annotated_sequences: int | None
    annotated_nt: int | None
    model_path: str | None = None
    peak_memory_gib: float | None = None
    settings: dict[str, str] = field(default_factory=dict)


def transcript_key(word: str) -> str:
    """bricks2marble names a protein ``g1|g1_t1|contig:4856-6096(+)``: the transcript is the second field (``plain``: the word itself)."""
    parts = word.split("|")
    return parts[1] if len(parts) > 1 else word


def _int(value: str | None) -> int | None:
    try:
        return None if value is None else int(value.replace(",", ""))
    except ValueError:
        return None


def parse_bricks2marble_log(text: str, tool: str, *, clamped_line: str | None = None) -> Bricks2MarbleLog:
    """Read a bricks2marble-based predictor's log. A log that is not a finished run (no ``Finished`` banner, no ``genes after postprocessing`` or
    ``annotated sequences`` line) is a :class:`PredictorError` naming ``tool``.

    ``clamped_line`` is the setting a predictor adds when it clamps its chunk length (Tiberius: ``chunk length (clamped to longest contig)``);
    ``None`` for one that never does.
    """
    settings: dict[str, str] = {}
    group_chunks: list[int] = []
    in_group = False
    for line in text.splitlines():
        stripped = line.rstrip()
        if _GROUP_CHUNK.match(stripped):
            in_group = True
            continue
        found = _CONFIG_LINE.match(stripped)
        if not found:
            continue
        key, value = found.group(1).strip(), found.group(2).strip()
        if key == "chunk length" and in_group:
            number = _int(value)
            if number is not None:
                group_chunks.append(number)
            in_group = False
        elif key not in settings:  # the first statement of a setting is the one the run was configured with
            settings[key] = value
    if "genes after postprocessing" not in settings or "annotated sequences" not in settings or not _FINISHED.search(text):
        possessive = f"{tool}'" if tool.endswith("s") else f"{tool}'s"
        raise PredictorError(f"{possessive} log is not that of a finished run (no 'Finished' banner with its counts): its output cannot be accounted for")
    counted = _COUNT.match(settings["annotated sequences"])
    memory = re.match(r"^([0-9.]+) GiB$", settings.get("peak memory", ""))
    batch = settings.get("batch size", settings.get("batch size for maximal chunk length"))
    return Bricks2MarbleLog(
        maximal_chunk_length=_int(settings.get("maximal chunk length")),
        chunk_length=_int(settings.get("chunk length")),
        clamped_chunk_length=_int(settings.get(clamped_line)) if clamped_line else None,
        batch_size=_int(batch),
        minimum_sequence_length=_int(settings.get("minimum sequence length", settings.get("minimal sequence size"))),
        softmasking=settings.get("Softmasking"),
        hmm_parallel_factor=_int(settings.get("HMM parallel factor")),
        group_chunk_lengths=tuple(group_chunks),
        genes_predicted=_int(settings.get(f"genes predicted by {tool}")),
        genes_after_postprocessing=_int(settings.get("genes after postprocessing")),
        annotated_sequences=_int(counted.group(1)) if counted else None,
        annotated_nt=_int(counted.group(2)) if counted and counted.group(2) else None,
        model_path=settings.get("Model path"),
        peak_memory_gib=float(memory.group(1)) if memory else None,
        settings=settings,
    )
