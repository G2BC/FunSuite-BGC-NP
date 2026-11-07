"""A tiny SYNTHETIC curated world for the unit tier of the curated-match decision (T600): entries of MIBiG and FunBGCs written the way ``funsuite setup --tools curated_bgc`` installs
them (T596, T597), the BGC-level rows ``reference_homology`` writes of them (T480, T598, T599) and a BGC of a few genes. Nothing here reads an installation, a database or the network.

The genome's taxon is taxid 1000 (a species); the fake taxonomy says what each other taxid is to it (:class:`FixedRelations`): 1000 R2 (same species), 1001 R3 (same genus), 1002 R4,
1003 R5, 1004 R1; any other taxid, and no taxid, is not assessed. Genes are named so that the role rules read them: "polyketide synthase" is backbone, "O-methyltransferase"
tailoring, "MFS transporter" transport, "transcription factor" regulation, no name unknown.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from funsuite_bgc_np import taxon_relation as taxrel
from funsuite_bgc_np.bgc_annotate import curated_match as cm
from funsuite_bgc_np.bgc_annotate.annotator import BgcInput
from funsuite_bgc_np.consolidation.models import CuratedMatchTaxon
from funsuite_bgc_np.curated_bgc import (
    POSITION_GENBANK,
    CrosswalkRow,
    CuratedCompound,
    FunbgcsCluster,
    FunbgcsGene,
    MibigEntry,
)
from funsuite_bgc_np.curated_bgc.compounds import NameRules

GENOME_TAXID = 1000
RELATIONS = {1000: "R2", 1001: "R3", 1002: "R4", 1003: "R5", 1004: "R1"}
RELEASE_MIBIG = "5.0rc1 (pre-release)"
RELEASE_FUNBGCS = "2026-10-02+654b43f"

#: The names of the roles (a gene of the synthetic entries): (product, expected role).
PKS = ("polyketide synthase", "backbone")
PKS2 = ("nonribosomal peptide synthetase", "backbone")
OMT = ("O-methyltransferase", "tailoring")
P450 = ("cytochrome P450", "tailoring")
MFS = ("MFS transporter", "transport")
TF = ("transcription factor", "regulation")
NONE = (None, "unknown")


class FixedRelations:
    """:class:`~funsuite_bgc_np.bgc_annotate.curated_match.TaxonRelations` with a table instead of a taxonomy."""

    def __init__(self, relations: Mapping[int, str] | None = None) -> None:
        self.relations = dict(RELATIONS if relations is None else relations)
        self.asked: list[int | None] = []

    def relation(self, taxid: int | None, name: str | None) -> CuratedMatchTaxon:
        self.asked.append(taxid)
        code = self.relations.get(taxid, taxrel.NOT_ASSESSED) if taxid is not None else taxrel.NOT_ASSESSED
        return CuratedMatchTaxon(
            taxid=taxid,
            name=name,
            relation=code,
            relation_name=taxrel.RELATION_NAMES[code],
            basis="synthetic" if code != taxrel.NOT_ASSESSED else ("entry_records_no_taxid" if taxid is None else "taxid_not_in_the_fake_taxonomy"),
            non_independent=(code in ("R0", "R1", "R2")) if code != taxrel.NOT_ASSESSED else None,
        )


def mibig_entry(
    accession: str,
    genes: Sequence[tuple[str | None, str]],
    *,
    status: str = "active",
    taxid: int | None = GENOME_TAXID,
    categories: Mapping[int, Sequence[str]] | None = None,
    module_genes: Sequence[int] = (),
    synthases: Sequence[int] = (),
    compounds: Sequence[str] = ("testoxin",),
    evidence: Sequence[str] = (),
    retirement_reasons: Sequence[str] = (),
    locus: str = "TEST0001.1",
) -> MibigEntry:
    """A MIBiG entry: ``genes`` are ``(product, role)`` pairs in the entry's order (the role is the expected one, not stored); proteins are ``<accession>:P<n>``."""
    annotations = []
    for index, (product, _role) in enumerate(genes, start=1):
        record: dict[str, Any] = {"id": f"P{index}"}
        if product is not None:
            record["product"] = product
        if categories and index in categories:
            record["functions"] = [{"name": name} for name in categories[index]]
        if len(record) > 1:
            annotations.append(record)
    return MibigEntry.from_dict(
        {
            "accession": accession,
            "version": "1",
            "status": status,
            "taxon": {"name": "Aspergillus testus", "taxid": taxid, "taxid_current": taxid, "fungal": True},
            "completeness": "unknown",
            "quality": "questionable",
            "retirement_reasons": list(retirement_reasons),
            "loci": [{"accession": locus, "evidence": [{"method": method, "references": []} for method in evidence]}],
            "biosynthesis": {
                "modules": [{"genes": [f"P{i}" for i in module_genes]}] if module_genes else [],
                "classes": [{"class": "terpene", "synthases": [f"P{i}" for i in synthases]}] if synthases else [],
            },
            "compounds": [{"name": name} for name in compounds],
            "gene_annotations": annotations,
            "proteins": [f"{accession}:P{i}" for i in range(1, len(genes) + 1)],
            "protein_source": "mibig_4.0_fasta",
        }
    )


def funbgcs_cluster(
    fbgc: str,
    genes: Sequence[tuple[str | None, str]],
    *,
    taxid: int | None = GENOME_TAXID,
    metabolite: str | None = "testoxin",
    positions: bool = True,
    unsearchable: Sequence[int] = (),
) -> FunbgcsCluster:
    """A FunBGCs entry: ``genes`` are ``(protein name, role)``; the gene ``i`` is ``<FBGC digits>G<i>``, 1,000 bp apart on alternating strands (or no position)."""
    built = []
    for index, (name, _role) in enumerate(genes, start=1):
        prot = f"PROT{fbgc[4:]}{index:02d}"
        built.append(
            FunbgcsGene(
                order=index,
                prot_id=prot,
                name=f"{name} G{index}" if name else None,
                position_basis=POSITION_GENBANK if positions else "proteins_csv_order",
                start=1 + (index - 1) * 1000 if positions else None,
                end=900 + (index - 1) * 1000 if positions else None,
                strand=(1 if index % 2 else -1) if positions else None,
                sequence_key=None if index in unsearchable else f"key-{prot}",
            )
        )
    return FunbgcsCluster(
        fbgc_id=fbgc,
        organism="Aspergillus testus",
        metabolite=metabolite,
        position_basis=POSITION_GENBANK if positions else "proteins_csv_order",
        genes=tuple(built),
        taxid=taxid,
        taxid_current=taxid,
        gene_count=len(built),
    )


def crosswalk_row(funbgcs: str, mibig: str, *, relation: str = "same_locus", shared: int = 6, funbgcs_genes: int = 6, mibig_genes: int = 6, rank: int = 1) -> CrosswalkRow:
    return CrosswalkRow(
        funbgcs_entry=funbgcs,
        mibig_entry=mibig,
        mibig_status="active",
        rank=rank,
        relation=relation,
        shared_genes=shared,
        funbgcs_genes=funbgcs_genes,
        mibig_genes=mibig_genes,
        fraction_of_funbgcs=round(shared / funbgcs_genes, 4),
        fraction_of_mibig=round(shared / mibig_genes, 4),
        mean_identity=99.0,
    )


def compound(name: str, *, inchikey: str | None, sources: Sequence[str], structure_source: str = "mibig") -> CuratedCompound:
    return CuratedCompound(
        compound_key=name.casefold(),
        name=name,
        structure_source=structure_source if inchikey else "none",
        inchikey=inchikey,
        sources=tuple(sources),
    )


def catalog(
    *,
    mibig: Sequence[MibigEntry] = (),
    funbgcs: Sequence[FunbgcsCluster] = (),
    crosswalk: Sequence[CrosswalkRow] = (),
    compounds: Sequence[CuratedCompound] = (),
) -> cm.ReferenceCatalog:
    return cm.ReferenceCatalog(
        mibig={entry.accession: entry for entry in mibig},
        funbgcs={cluster.fbgc_id: cluster for cluster in funbgcs},
        crosswalk=list(crosswalk),
        compounds={c.compound_key: c for c in compounds},
        roles=cm.RoleRules.load(),
        names=NameRules.load(),
        provenance={"manifest": None},
    )


def bgc(genes: int = 7, *, core: Sequence[str] = ("G1",), bgc_id: str = "BGC_001") -> BgcInput:
    """A BGC of ``genes`` genes ``G1`` ..., 1,000 bp apart on alternating strands; ``core`` the genes the BGC Mining tools call core (and the core extent is the whole BGC)."""
    tags = tuple(f"G{i}" for i in range(1, genes + 1))
    return BgcInput(
        bgc_id=bgc_id,
        scaffold="scaf1",
        start=1,
        end=genes * 1000,
        locus_tags=tags,
        core_locus_tags=tuple(core),
        core_extent_locus_tags=tags,
        gene_coordinates={tag: (1 + i * 1000, 900 + i * 1000, 1 if (i + 1) % 2 else -1) for i, tag in enumerate(tags)},
    )


def mibig_row(
    accession: str,
    pairs: Sequence[tuple[str, int, float]],
    total: int,
    *,
    evidence_id: str | None = None,
    label_eligible: Any = True,
    taxid: int | None = GENOME_TAXID,
    entry_class: Sequence[str] | None = None,
) -> dict[str, Any]:
    """A ``mibig_entry_similarity`` row: ``pairs`` are ``(BGC gene, reference gene number, identity as a fraction)``; ``entry_class`` (T510) the MIBiG classes the row was judged under (``None``: not recorded)."""
    return {
        "feature_type": cm.MIBIG_ENTRY_ROWS,
        "feature_label": f"{accession} (Aspergillus testus)",
        "db_version": RELEASE_MIBIG,
        "evidence_id": evidence_id or f"ev-{accession}",
        "qualifiers": {
            "mibig_accession": accession,
            "ref_genes_total": total,
            "ref_genes_matched": len(pairs),
            "rank": 1,
            "label_eligible": label_eligible,
            "entry_taxid": taxid,
            "entry_class": list(entry_class) if entry_class is not None else None,
            "pairs": [
                {"locus_tag": tag, "reference": f"{accession}:P{number}", "identity": identity, "q_coverage": 0.9, "t_coverage": 0.9, "bitscore": 300.0, "reference_name": f"P{number}"}
                for tag, number, identity in pairs
            ],
        },
    }


def funbgcs_row(
    fbgc: str,
    pairs: Sequence[tuple[str, int, float]],
    total: int,
    *,
    evidence_id: str | None = None,
    collinearity: Mapping[str, Any] | None = None,
    taxid: int | None = GENOME_TAXID,
) -> dict[str, Any]:
    """A ``funbgcs_entry_similarity`` row: ``pairs`` are ``(BGC gene, reference gene number, identity as a FRACTION)``; the row writes the percent (T599's pair schema)."""
    return {
        "feature_type": cm.FUNBGCS_ENTRY_ROWS,
        "feature_label": f"testoxin ({fbgc})",
        "db_version": RELEASE_FUNBGCS,
        "evidence_id": evidence_id or f"ev-{fbgc}",
        "qualifiers": {
            "funbgcs_accession": fbgc,
            "ref_genes_total": total,
            "ref_genes_matched": len(pairs),
            "rank": 1,
            "label_eligible": True,
            "entry_taxid_genbank": taxid,
            "entry_taxid_genbank_current": taxid,
            "collinearity": dict(collinearity) if collinearity is not None else None,
            "pairs": [
                {"source_locus": tag, "target_locus": f"XP_{number}", "target_id": f"PROT{fbgc[4:]}{number:02d}", "identity": round(100 * identity, 2), "target_order": number}
                for tag, number, identity in pairs
            ],
            "ref_genes_unmatched": [],
        },
    }


def kcb_row(accession: str, *, label_eligible: Any = True, collinearity: Mapping[str, Any] | None = None, synteny: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """A ``mibig_hit`` row (KnownClusterBlast): the accession carries the entry version, as KnownClusterBlast writes it."""
    q: dict[str, Any] = {"accession": f"{accession}.1", "label_eligible": label_eligible, "similarity_one_to_one": 100, "synteny_genes": [dict(p) for p in synteny]}
    if collinearity is not None:
        q["collinearity"] = dict(collinearity)
    return {"feature_type": cm.KCB_ROWS, "feature_label": accession, "db_version": RELEASE_MIBIG, "evidence_id": f"kcb-{accession}", "qualifiers": q}


def all_pairs(count: int, *, identity: float = 0.99, skip: Sequence[int] = ()) -> list[tuple[str, int, float]]:
    """The pairs of BGC genes G1.. to reference genes 1.. (``G<i>`` to gene ``i``), leaving out the reference genes in ``skip``."""
    return [(f"G{i}", i, identity) for i in range(1, count + 1) if i not in skip]


#: An entry of ten genes: a backbone gene, five tailoring, a transporter, a regulator and two tailoring (the last without a name: ``unknown``).
TEN = [PKS, OMT, P450, OMT, P450, OMT, MFS, TF, OMT, NONE]
#: An entry with two backbone genes.
TWO_BACKBONE = [PKS, PKS2, OMT, OMT, MFS, TF]
SIX = [PKS, OMT, P450, MFS, TF, NONE]
