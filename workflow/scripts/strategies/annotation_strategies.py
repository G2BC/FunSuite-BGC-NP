"""BGC Annotate strategies (T265)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .base import BgcAnnotateStrategy, run_step_command

logger = logging.getLogger(__name__)


class EnsembleAnnotationStrategy(BgcAnnotateStrategy):
    """BGC Annotate via ``funsuite bgc-annotate``: every listed annotator on the genes of the consolidated BGCs, each
    run once per distinct protein and cached (``docs/bgc_annotate.md`` §1-§3, §8), into one report.

    ``annotators`` is the ``tools.bgc_annotate`` list, passed as ``--annotators`` even when empty, so the command runs
    exactly the configured annotators and never its own default list; with none the report says no annotator ran.
    ``config["eggnog_sensitive"]`` (T594, ``bgc_annotate.eggnog_mapper.sensitive``) adds ``--eggnog-sensitive``: eggNOG-mapper's opt-in
    sensitive search (still on the Fungi-only database). ``config["deeptmhmm2"]`` false (T655, ``bgc_annotate.deeptmhmm2.enabled: false``) adds
    ``--no-deeptmhmm2``: DeepTMHMM2 is left out of the InterProScan run (it is on when the key is absent). ``config["host_context"]``
    (T677 D2, ``bgc_annotate.host_context``: ``plant``, ``animal`` or ``both``; ``unknown`` or absent names no flag, the command's default)
    adds ``--host-context``: the host the annotators whose positive class needs one read. ``config["holdout"]`` (T441 part (a), ``bgc_annotate.holdout``: ``species`` or ``genus``;
    ``none`` or absent names no flag) adds ``--holdout`` and each taxid of ``config["exclude_reference_taxon"]`` (``bgc_annotate.exclude_reference_taxon``) one
    ``--exclude-reference-taxon``: references of the genome's own species or genus, or of a taxon, are left out of ``reference_homology``.
    ``config["reference_search_depth"]`` (``bgc_annotate.reference_search_depth``: a number above 25, or 0 for ``all``; 25 or absent names no flag) adds ``--reference-search-depth``: the
    targets DIAMOND keeps per query and database for a hold-out to read.
    ``config["structure_search_scope"]`` (T287 split (b), ``bgc_annotate.structure_search.scope``: ``dark``; ``all`` or absent names no flag) adds
    ``--structure-search-scope`` when the opt-in ``structure_search`` annotator is in ``annotators``.
    """

    name: str = "ensemble"

    def annotate(
        self,
        consolidated_json: Path,
        output_json: Path,
        annotators: Sequence[str],
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> Path:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        host_context = str((config or {}).get("host_context") or "unknown")
        holdout = str((config or {}).get("holdout") or "none")
        excluded_taxa = [str(int(taxid)) for taxid in ((config or {}).get("exclude_reference_taxon") or [])]
        search_scope = str((config or {}).get("structure_search_scope") or "all")
        depth = (config or {}).get("reference_search_depth")
        depth = 25 if depth is None else int(depth)
        cmd = [
            "funsuite",
            "bgc-annotate",
            str(consolidated_json),
            "--output",
            str(output_json),
            f"--annotators={','.join(str(name) for name in annotators)}",
            *(["--eggnog-sensitive"] if (config or {}).get("eggnog_sensitive") else []),
            *(["--no-deeptmhmm2"] if not (config or {}).get("deeptmhmm2", True) else []),
            *(["--host-context", host_context] if host_context != "unknown" else []),
            *(["--holdout", holdout] if holdout != "none" else []),
            *(["--structure-search-scope", search_scope] if search_scope != "all" and "structure_search" in annotators else []),
            *(arg for taxid in excluded_taxa for arg in ("--exclude-reference-taxon", taxid)),
            *(["--reference-search-depth", "all" if depth == 0 else str(depth)] if depth != 25 else []),
        ]
        run_step_command(
            cmd,
            name="EnsembleAnnotationStrategy",
            timeout_key="bgc_annotate",
            config=config,
            log_file=log_file,
            threads=threads,
        )
        return output_json
