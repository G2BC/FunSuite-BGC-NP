"""Chemical Structure prediction strategies."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .base import run_step_command, StructurePredictionStrategy

logger = logging.getLogger(__name__)

#: The model ``funsuite chemical-structure --paras`` asks when ``chemical_structure.paras.model`` names none (``paras.PARAS_DEFAULT_MODEL``,
#: which the strategies do not import: a test keeps the two equal).
PARAS_DEFAULT_MODEL = "paras"


def _is_false(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("0", "false", "no", "off")
    return value is False


def paras_enabled(config: dict[str, Any] | None) -> bool:
    """Whether ``chemical_structure.paras.enabled`` asks Chemical Structure for PARAS: **on by default** (T453, board decision 56), off only
    for ``false`` or one of the strings ``"0"``, ``"false"``, ``"no"`` and ``"off"`` (case and surrounding space ignored:
    ``snakemake --config`` gives a string); a missing key, ``null`` and every other value mean on.
    The ``onstart`` gate reads the switch with ``setup_tools.chemical_structure_paras_from_config``, which a test keeps equal to this.
    """
    return not _is_false(((config or {}).get("paras") or {}).get("enabled"))


#: The values ``chemical_structure.gene_scope`` may name (T443 part b): ``funsuite chemical-structure --gene-scope``'s choices
#: (``funsuite_bgc_np.consolidation.models.GENE_SCOPES``, which the strategies do not import: a test keeps the two equal).
GENE_SCOPES = ("core", "envelope")


def gene_scope_cli_options(config: dict[str, Any] | None) -> list[str]:
    """``--gene-scope <scope>`` for a ``chemical_structure:`` section that names one, else nothing (T443 part b).

    The scope is the genes of each BGC the step reads: ``core`` (``funsuite chemical-structure``'s own default, which a section
    that names none keeps) or ``envelope`` (the whole BGC, as before T443). A value that is neither is refused here and, at parse
    time, by ``common.smk`` (``_check_chemical_structure_gene_scope``).
    """
    scope = (config or {}).get("gene_scope")
    if scope in (None, ""):
        return []
    if scope not in GENE_SCOPES:
        raise ValueError(
            f"chemical_structure.gene_scope must be one of {', '.join(GENE_SCOPES)}, not {scope!r}: the genes of each BGC the "
            "structure step reads (the core extent, or the whole envelope)"
        )
    return ["--gene-scope", str(scope)]


def paras_cli_options(config: dict[str, Any] | None) -> list[str]:
    """``--paras --paras-model <model>`` for a ``chemical_structure:`` section that leaves PARAS on (the default), ``--no-paras`` for
    one that turns it off (T243, T453)."""
    if not paras_enabled(config):
        return ["--no-paras"]
    model = ((config or {}).get("paras") or {}).get("model") or PARAS_DEFAULT_MODEL
    return ["--paras", "--paras-model", str(model)]


class EnsembleStructureStrategy(StructurePredictionStrategy):
    """Default Chemical Structure: antiSMASH harvest, Stachelhaus-NN for uncalled A domains, RAIChU, BGC-MAP.

    MASPR is not part of the ensemble run itself; its calls enter it through
    ``funsuite chemical-structure --maspr-output <funsuite maspr JSON>`` (see the ``maspr`` strategy). PARAS joins any of the three
    strategies unless ``chemical_structure.paras.enabled`` is false (``--paras --paras-model`` or ``--no-paras``, :func:`paras_cli_options`;
    on by default since T453).
    """

    name: str = "ensemble"

    def predict(
        self,
        consolidated_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> tuple[Path, Path]:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "chemical-structure",
            str(consolidated_json),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
            "--engine",
            "ensemble",
            *paras_cli_options(config),
            *gene_scope_cli_options(config),
        ]

        run_step_command(cmd, name="EnsembleStructureStrategy", timeout_key="chemical_structure", config=config, log_file=log_file, threads=threads)

        return output_json, output_tsv


class RaichuStructureStrategy(StructurePredictionStrategy):
    """RAIChU enzymatic combinatorial structure assembly strategy."""

    name: str = "raichu"

    def predict(
        self,
        consolidated_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> tuple[Path, Path]:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "chemical-structure",
            str(consolidated_json),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
            "--engine",
            "raichu",
            *paras_cli_options(config),
            *gene_scope_cli_options(config),
        ]

        run_step_command(cmd, name="RaichuStructureStrategy", timeout_key="chemical_structure", config=config, log_file=log_file, threads=threads)

        return output_json, output_tsv


class MasprStructureStrategy(StructurePredictionStrategy):
    """A-domain substrates from upstream MASPR, no RAIChU synthesis (T37, T190).

    Runs ``funsuite chemical-structure --engine maspr``: every A domain the structure route allows (the NRPS assembly
    line that passed gates G1 to G6, the NRPS-like cores; T233) is answered by upstream's predictor
    (``maspr_server.py``'s route function), called in-process by a batch driver in the ``funsuite-maspr``
    helper environment named by ``config["maspr_env"]`` / ``$FUNSUITE_MASPR_ENV`` (no server, no port);
    AT domains keep their antiSMASH values.
    ``config["maspr_k"]`` and ``config["maspr_flank"]`` are forwarded; the driver runs under
    ``timeouts.chemical_structure``. ``config["maspr_startup_timeout"]`` (the wait for the server that no
    longer exists) was removed in T190 and is refused.
    """

    name: str = "maspr"

    def predict(
        self,
        consolidated_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> tuple[Path, Path]:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "chemical-structure",
            str(consolidated_json),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
            "--engine",
            "maspr",
        ]
        cfg = config or {}
        if cfg.get("maspr_startup_timeout") is not None:
            raise ValueError(
                "chemical_structure.maspr_startup_timeout was removed in T190: MASPR no longer runs a server, so "
                "there is no start-up to wait for; upstream's predictor is called by a batch driver "
                "process in the funsuite-maspr environment. Drop the key: the driver run is bounded "
                "by timeouts.chemical_structure (--timeout-min)."
            )
        if cfg.get("maspr_env"):
            cmd += ["--maspr-env", str(cfg["maspr_env"])]
        if cfg.get("maspr_k") is not None:
            cmd += ["--maspr-k", str(cfg["maspr_k"])]
        if cfg.get("maspr_flank") is not None:
            cmd += ["--maspr-flank", str(cfg["maspr_flank"])]
        cmd += paras_cli_options(cfg)
        cmd += gene_scope_cli_options(cfg)

        run_step_command(cmd, name="MasprStructureStrategy", timeout_key="chemical_structure", config=config, log_file=log_file, threads=threads)

        return output_json, output_tsv

