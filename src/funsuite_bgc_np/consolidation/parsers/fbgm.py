"""Parser for f-BGM ``putative_BGC.csv`` (https://github.com/bingozhyr/f-BGM).

``f-bgm.py -p <dir>`` writes every run to ``<dir>/prediction_result/<unix time>/``. A re-run
in the same directory adds a newer timestamp directory and keeps the older ones, and a failed
run (upstream catches its own exceptions and exits 0) leaves one without ``putative_BGC.csv``.
Only the newest run is read; when it has no CSV the parser raises instead of falling back to
an older run.

The columns are those ``src/model/fbgm/bgc_prediction.py`` writes (:data:`FBGM_CSV_COLUMNS`);
any other header raises. ``start`` / ``end`` are the 1-based inclusive gene bounds upstream
reads from the GFF or GenBank, ``pep_id`` a Python list repr, ``putative_core_enzyme`` and
``pfam_description`` Python dict reprs keyed by gene (core-enzyme labels, which numpy 2 writes
as ``np.str_('PKS')``, and Pfam names such as ``ketoacyl-synt``). ``method`` is
``upstream:f-bgm@<clone commit>`` from the ``fbgm_manifest.json`` the wrapper writes.
"""

from __future__ import annotations

import ast
import csv
import logging
import re
from pathlib import Path
from typing import Any

from ..models import upstream_method
from ..ontology import standardize_scaffold_name
from .base import BaseParser, RawBGC, safe_read_json

logger = logging.getLogger(__name__)

#: Upstream tool name used in ``method`` labels (``upstream:f-bgm@<commit>``).
FBGM_TOOL = "f-bgm"
FBGM_CSV_NAME = "putative_BGC.csv"
FBGM_MANIFEST_NAME = "fbgm_manifest.json"
#: What ``f-bgm.py`` says when no putative BGC passes the prediction-score threshold (T589). Upstream raises it as
#: ``Exception("No BGC identified. ...")`` at ``src/model/fbgm/bgc_prediction.py:219`` (pinned commit ``1d5430b``), after the whole model ran and before
#: any ``putative_BGC.csv`` is written, and ``f-bgm.py:409-410`` catches it and prints ``Exception: <message>`` with exit code 0. It is an
#: answer ("no BGC at this threshold"), not an error of the run; any other printed exception, and any other wording of this one, is a failure.
FBGM_NO_BGC_MESSAGE = (
    "No BGC identified. Please try to adjust the prediction score threshold for more possible results."
)
#: ``result`` of ``fbgm_manifest.json`` for a run that ended with :data:`FBGM_NO_BGC_MESSAGE`.
FBGM_RESULT_NO_BGC = "no_bgc_identified"
FBGM_CSV_COLUMNS = (
    "BGC_id",
    "contig",
    "start",
    "end",
    "#pep",
    "pep_id",
    "putative_core_enzyme",
    "pfam_description",
    "confidence_score (mean)",
    "confidence_score (max)",
)

_NP_STR = re.compile(r"np\.str_\((['\"][^'\"]*['\"])\)")


def fbgm_run_dirs(tool_dir: Path) -> list[Path]:
    """``prediction_result/<unix time>/`` run directories, oldest first."""
    root = Path(tool_dir) / "prediction_result"
    if not root.is_dir():
        return []
    runs = [entry for entry in root.iterdir() if entry.is_dir() and entry.name.isdigit()]
    return sorted(runs, key=lambda entry: int(entry.name))


def latest_fbgm_run_dir(tool_dir: Path) -> Path | None:
    """The newest ``prediction_result/<unix time>/`` directory, or ``None``."""
    runs = fbgm_run_dirs(tool_dir)
    return runs[-1] if runs else None


def fbgm_no_bgc_record(tool_dir: Path, run_dir: Path | None) -> str | None:
    """The upstream message of a run that identified no BGC, or ``None`` (T589).

    The wrapper writes ``result: "no_bgc_identified"``, ``upstream_message`` and the ``run_dir`` it applies to into ``fbgm_manifest.json``
    when ``f-bgm.py`` printed exactly :data:`FBGM_NO_BGC_MESSAGE`. The record counts only for the newest run directory it names: a
    newer run that failed (upstream exits 0 either way) is not covered by an older run's record, and a directory with a CSV needs none.
    """
    if run_dir is None:
        return None
    manifest = safe_read_json(Path(tool_dir) / FBGM_MANIFEST_NAME)
    if not isinstance(manifest, dict) or manifest.get("result") != FBGM_RESULT_NO_BGC:
        return None
    try:
        named = run_dir.relative_to(Path(tool_dir)).as_posix()
    except ValueError:
        return None
    if manifest.get("run_dir") != named or manifest.get("upstream_message") != FBGM_NO_BGC_MESSAGE:
        return None
    return FBGM_NO_BGC_MESSAGE


def fbgm_method_label(manifest: dict[str, Any]) -> str:
    """``upstream:f-bgm@<clone commit>`` (``unknown`` when the manifest lacks the commit)."""
    commit = manifest.get("source_commit")
    return upstream_method(FBGM_TOOL, str(commit)[:7] if commit else "unknown")


def _literal(value: str, expected: type, where: str) -> Any:
    try:
        parsed = ast.literal_eval(_NP_STR.sub(r"\1", value))
    except (ValueError, SyntaxError, TypeError) as exc:
        raise ValueError(f"{where}: cannot read {value!r} as a Python literal") from exc
    if not isinstance(parsed, expected):
        raise TypeError(f"{where}: expected a {expected.__name__}, got {value!r}")
    return parsed


class FBGMParser(BaseParser):
    """Parses the newest f-BGM run's ``putative_BGC.csv``."""

    tool_name = "f-BGM"

    def __init__(self) -> None:
        super().__init__()
        self._notes: list[str] = []

    def run_notes(self) -> list[str]:
        return list(self._notes)

    def can_parse(self, tool_dir: Path) -> bool:
        return tool_dir.is_dir() and latest_fbgm_run_dir(tool_dir) is not None

    def parse(
        self,
        tool_dir: Path,
        sample_name: str,
        known_scaffolds: set[str] | None = None,
    ) -> list[RawBGC]:
        self._notes = []
        run_dir = latest_fbgm_run_dir(tool_dir) if tool_dir.is_dir() else None
        if run_dir is None:
            return []
        csv_file = run_dir / FBGM_CSV_NAME
        if not csv_file.is_file():
            no_bgc = fbgm_no_bgc_record(tool_dir, run_dir)
            if no_bgc is not None:
                # f-BGM ran and identified no BGC at its prediction-score threshold (T589): an empty answer, not a failed run.
                self._notes = [
                    f"f-bgm.py ran and printed 'Exception: {no_bgc}': it identified no BGC at its prediction-score threshold "
                    f"(run {run_dir.name}; an empty answer, not a failed run)"
                ]
                return []
            raise FileNotFoundError(
                f"The newest f-BGM run {run_dir} has no {FBGM_CSV_NAME}: that run failed "
                "(f-bgm.py prints 'Exception: ...' and exits 0). Older runs are not read in its "
                "place; re-run 'funsuite fbgm' or delete the incomplete run directory."
            )

        manifest = safe_read_json(tool_dir / FBGM_MANIFEST_NAME)
        if not isinstance(manifest, dict):
            logger.warning(
                "%s: no %s found; the method label carries no clone commit",
                tool_dir,
                FBGM_MANIFEST_NAME,
            )
            manifest = {}
        method = fbgm_method_label(manifest)

        raw_bgcs: list[RawBGC] = []
        with open(csv_file, encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            if tuple(reader.fieldnames or ()) != FBGM_CSV_COLUMNS:
                raise ValueError(
                    f"{csv_file}: unexpected f-BGM header {reader.fieldnames}; expected "
                    f"{list(FBGM_CSV_COLUMNS)} (bgc_prediction.py of f-BGM "
                    f"{manifest.get('pinned_commit', 'at the pinned commit')})."
                )
            for line_no, row in enumerate(reader, start=2):
                where = f"{csv_file}:{line_no}"
                try:
                    start = int(row["start"])
                    end = int(row["end"])
                    pep_count = int(row["#pep"])
                    score_mean = float(row["confidence_score (mean)"])
                    score_max = float(row["confidence_score (max)"])
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"{where}: non-numeric coordinate, #pep or score") from exc

                all_genes = [str(gene) for gene in _literal(row["pep_id"], list, where)]
                core = {
                    str(gene): [str(label) for label in labels]
                    for gene, labels in _literal(row["putative_core_enzyme"], dict, where).items()
                }
                pfam = _literal(row["pfam_description"], dict, where)

                classes: list[str] = []
                for labels in core.values():
                    for label in labels:
                        if label not in classes:
                            classes.append(label)

                raw_bgcs.append(
                    RawBGC(
                        tool_name=self.tool_name,
                        original_id=row["BGC_id"],
                        scaffold=standardize_scaffold_name(row["contig"], known_scaffolds),
                        start=start,
                        end=end,
                        raw_class=", ".join(classes) if classes else "Other",
                        score=score_mean,
                        method=method,
                        core_genes=list(core),
                        all_genes=all_genes,
                        domains=[
                            {"locus_tag": str(gene), "domain": str(desc), "source": "f-BGM"}
                            for gene, descriptions in pfam.items()
                            for desc in (descriptions if isinstance(descriptions, list) else [descriptions])
                        ],
                        metadata={
                            "pep_count": pep_count,
                            "confidence_score_max": score_max,
                            "putative_core_enzyme": core,
                            "run_dir": str(run_dir.relative_to(tool_dir)),
                        },
                    )
                )

        return raw_bgcs
