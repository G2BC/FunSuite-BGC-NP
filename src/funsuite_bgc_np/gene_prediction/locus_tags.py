"""Gene Prediction's locus tags: the identity of a predicted gene (T551, T544 D9, ``docs/gene_prediction.md`` §5.3).

A locus tag is ``<record id>_g<NNNNN>``: the record's id (the VERSION id the tools of BGC Mining use for a scaffold, ``SSB000001.1``), the
separator ``_g`` and an ordinal that grows by ``step`` (10) in order of the gene's start position, written with at least ``digits`` (5)
digits: ``SSB000001.1_g00010``, ``SSB000001.1_g00020`` ... The steps of ten leave room between two genes for a model a later card finds
(a host model, a projection) without renumbering the others. The tags are assigned to the kept models after the whole gate, so they depend on
the final set and on nothing else: two runs on the same candidates give the same tags.

**A ``.`` in a tag (D9).** The decision keeps the record id as it is, dot and version included, and falls back to ``<record id with "." replaced
by "_">_g<NNNNN>`` if a tool of BGC Mining refuses a dot in a locus tag (``tests/test_gene_prediction_locus_tags_tools.py`` runs antiSMASH,
FunBGCeX, CASSIS and BiG-SCAPE on a Gene Prediction GenBank; the switch is ``TOOL_DEFAULTS["gene_prediction"]["locus_tag"]["keep_dots"]``).

**What a tag may hold.** Letters, digits, ``.``, ``_`` and ``-``: any other character of the record id becomes ``_``, so a tag is one token in a
GenBank qualifier, a GFF3 attribute and the first word of a FASTA header. The FASTA + GFF3 synthesis of the consolidation
(:func:`~funsuite_bgc_np.consolidation.genome_io.create_records_from_fasta_gff`) cuts a locus tag at ``-T`` and at ``.t`` (it reads a
transcript suffix off an NCBI gene id such as ``gene-T1``); a record id that holds either would lose its end on that route, so the ``-`` or the
``.`` of such a pair becomes ``_`` and both routes read the same tag.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from ..defaults import TOOL_DEFAULTS
from .gate import GateModel

#: The characters a record id keeps in a locus tag; any other becomes ``_``.
_NOT_TAG_CHARACTER = re.compile(r"[^A-Za-z0-9._-]")


@dataclass(frozen=True)
class LocusTagScheme:
    """The locus-tag scheme, ``TOOL_DEFAULTS["gene_prediction"]["locus_tag"]`` (D9)."""

    separator: str
    digits: int
    step: int
    keep_dots: bool

    @classmethod
    def from_defaults(cls) -> LocusTagScheme:
        scheme = TOOL_DEFAULTS["gene_prediction"]["locus_tag"]
        return cls(
            separator=str(scheme["separator"]),
            digits=int(scheme["digits"]),
            step=int(scheme["step"]),
            keep_dots=bool(scheme["keep_dots"]),
        )

    def describe(self, prefix: str) -> str:
        """The scheme as a pattern for one record: ``SSB000001.1_g<NNNNN>``."""
        return f"{prefix}{self.separator}<{'N' * self.digits}>"


def locus_tag_prefix(record_id: str, scheme: LocusTagScheme | None = None) -> str:
    """The part of every locus tag that comes from the record id (see the module docstring): characters outside ``A-Za-z0-9._-`` become ``_``,
    so does a ``.`` when ``keep_dots`` is false (D9's fallback B), and the ``-T`` / ``.t`` pairs the FASTA + GFF3 reader would cut lose their separator.
    An id with nothing usable in it is ``sequence``."""
    scheme = scheme or LocusTagScheme.from_defaults()
    prefix = _NOT_TAG_CHARACTER.sub("_", record_id.strip())
    if not scheme.keep_dots:
        prefix = prefix.replace(".", "_")
    prefix = prefix.replace("-T", "_T").replace(".t", "_t")
    return prefix or "sequence"


def assign_locus_tags(models: Sequence[GateModel], record_id: str, scheme: LocusTagScheme | None = None) -> list[tuple[str, GateModel]]:
    """The kept ``models`` with their locus tags, in the order of their start position (ties: end, strand, tool, candidate id: the gate's order).

    The ordinal of the ``n``-th gene (counting from 1) is ``n * step``, zero-padded to ``digits`` (more digits when a sequence holds more genes
    than ``digits`` allow, and the tags stay unique).
    """
    scheme = scheme or LocusTagScheme.from_defaults()
    prefix = locus_tag_prefix(record_id, scheme)
    ordered = sorted(models, key=lambda m: (m.start, m.end, m.strand, m.candidate.tool, m.candidate.candidate_id))
    return [
        (f"{prefix}{scheme.separator}{(index + 1) * scheme.step:0{scheme.digits}d}", model) for index, model in enumerate(ordered)
    ]
