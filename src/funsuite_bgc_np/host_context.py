"""The host context of a sample: where the host of the organism lives (T677 D2, board decision 79).

Whether a fungus is a plant pathogen, an animal (human) pathogen, both or neither is not in a genome, and the
evidence that works for one host is largely disjoint from the evidence that works for the other
(``docs/bgc_annotate.md`` §32): an apoplast probability on a *Trichophyton* protein is a type error, not weak
evidence. So the host is an explicit, sample-level input, never inferred from the organism or the genome:

* ``plant``, ``animal`` (humans included: the user, 2026-11-04), ``both``, or ``unknown`` (the default).
* Under ``unknown`` only the host-agnostic layers run. An annotator whose positive class needs a declared host
  records itself ``not_requested`` with :data:`HOST_CONTEXT_UNDECLARED_REASON`, a visible and explainable absence.
* It is an option of BGC Annotate on every path: ``funsuite bgc-annotate --host-context``, the Snakemake key
  ``bgc_annotate.host_context``, a web job's JSON string ``host_context`` and the launcher's list. The runner
  hands it to every annotator as ``AnnotatorContext.options["host_context"]`` (:data:`HOST_CONTEXT_OPTION`) and
  records it in the report's ``metadata.host_context``; a web job also records it in
  ``metadata.parameters.bgc_annotate.host_context``.
* The curated-Starship batch (``scripts/starbase_batch``) names none, so its runs are ``unknown``.

This module has no heavy import, so the CLI, the server, the runner and the annotators of the virulence track share
one list and one wording. Each lane card reads the host through :func:`host_context_of` and decides its own gate with
:func:`host_gate_reason`; none re-types the list.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

#: The four values, in the order the launcher lists them (the default first).
HOST_CONTEXTS: tuple[str, ...] = ("unknown", "plant", "animal", "both")
#: Declared nothing: the default on every path.
DEFAULT_HOST_CONTEXT = "unknown"
#: The two host tracks a tool's positive class can belong to (``both`` is both of them, ``unknown`` neither).
HOST_TRACKS: tuple[str, ...] = ("plant", "animal")
#: The key of ``AnnotatorContext.options`` the runner puts the host context under, for every annotator.
HOST_CONTEXT_OPTION = "host_context"
#: Why an annotator whose positive class needs a declared host did not run under ``unknown`` (T677 D2).
HOST_CONTEXT_UNDECLARED_REASON = "host context undeclared"
#: How to declare it, on each path (the CLI help, the pre-flight and the web error say the same).
HOST_CONTEXT_HOW = (
    "funsuite bgc-annotate --host-context {plant,animal,both}, bgc_annotate.host_context in config/config.yaml, "
    "or the launcher's host context"
)


def check_host_context(value: object) -> str:
    """``value`` as a host context, or a ``ValueError`` naming the four values. Only a string of the list passes: a
    boolean, a number, a different case or ``None`` is refused, never coerced."""
    if not isinstance(value, str) or value not in HOST_CONTEXTS:
        raise ValueError(f"host_context must be one of {', '.join(HOST_CONTEXTS)}, not {value!r}")
    return value


def host_context_of(options: Mapping[str, Any] | None) -> str:
    """The host context an annotator was handed (``AnnotatorContext.options``): :data:`DEFAULT_HOST_CONTEXT` when the
    options name none, a ``ValueError`` when they name something that is not a host context."""
    if not options or HOST_CONTEXT_OPTION not in options:
        return DEFAULT_HOST_CONTEXT
    return check_host_context(options[HOST_CONTEXT_OPTION])


def host_tracks(host_context: str) -> tuple[str, ...]:
    """The host tracks ``host_context`` declares: ``plant``, ``animal``, both of them for ``both``, none for ``unknown``."""
    check_host_context(host_context)
    return {"plant": ("plant",), "animal": ("animal",), "both": HOST_TRACKS, "unknown": ()}[host_context]


def host_allows(host_context: str, tracks: Iterable[str]) -> bool:
    """Whether a tool whose positive class occurs in the host ``tracks`` (``("plant",)`` for EffectorP, ``("animal",)``
    for FunVFPred) may run under ``host_context``: it needs a declared host in at least one of its tracks."""
    wanted = set(tracks)
    unknown = wanted - set(HOST_TRACKS)
    if unknown:
        raise ValueError(f"a host track is one of {', '.join(HOST_TRACKS)}, not {', '.join(sorted(unknown))}")
    return bool(wanted & set(host_tracks(host_context)))


def host_gate_reason(host_context: str, tracks: Iterable[str], what: str) -> str | None:
    """``None`` when a tool of the host ``tracks`` may run under ``host_context``; else the reason it records itself
    ``not_requested`` with. ``what`` names its positive class (``"EffectorP's positive class"``): under ``unknown``
    the reason is :data:`HOST_CONTEXT_UNDECLARED_REASON` and how to declare one, under a host of the other track it
    says which host was declared and that ``what`` does not occur in this input."""
    tracks = tuple(tracks)
    if host_allows(host_context, tracks):
        return None
    if host_context == DEFAULT_HOST_CONTEXT:
        return f"{HOST_CONTEXT_UNDECLARED_REASON} ({HOST_CONTEXT_HOW})"
    return f"host context is {host_context}; {what} does not occur in this input"
