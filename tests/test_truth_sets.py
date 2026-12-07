"""Schema of the truth sets of the held-out genomes (``tests/benchmark/truth_sets/``).

Unit tier, no network and no genome: the tests read the committed files and check what a benchmark relies on. Every row has a review status
(``reviewed``, or ``auto`` for a row drafted and not yet read: none today), a class from the two allowed values, a DOI-shaped primary reference
and at least one locus tag; every locus tag exists in the committed list of the assembly's locus tags; the coordinates of a cluster are the minimum and
maximum CDS extents of its tags; a row drafted from the literature has one line of evidence per locus tag; the files carry the columns that
``tests/benchmark/curated_holdout_af293.py`` reads. The counts are pinned so that a change of a set, or of its review status, is visible in review.
"""

from __future__ import annotations

import importlib.util
import sys
from collections import Counter
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location("truth_sets_loader", Path(__file__).resolve().parent / "benchmark" / "truth_sets" / "loader.py")
assert _SPEC is not None and _SPEC.loader is not None
loader = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = loader
_SPEC.loader.exec_module(loader)

#: The columns ``curated_holdout_af293.py`` reads from a truth file.
BENCHMARK_COLUMNS = ("cluster", "contig", "start", "end", "locus_tags", "backbone_genes", "mibig_accession")

#: (clusters, experimentally_bounded, reviewed) per assembly: pinned so that a change is a deliberate edit.
COUNTS = {
    "GCF_000011425.1": (22, 2, 22),
    "GCF_000149615.1": (18, 1, 18),
    "GCF_028828025.1": (0, 0, 0),
    "GCF_000226395.1": (5, 1, 5),
    "GCF_000240135.3": (11, 0, 11),
    "GCF_000143535.2": (3, 0, 3),
}
#: The rows that say ``auto`` (drafted, not yet read), by assembly: a new row is named here until it is accepted. None today.
NOT_YET_REVIEWED: dict[str, set[str]] = {}

ASSEMBLIES = tuple(loader.ASSEMBLIES)


def test_every_assembly_has_its_files() -> None:
    assert set(COUNTS) == set(ASSEMBLIES)
    for assembly in ASSEMBLIES:
        for name in ("clusters.csv", "compounds.csv", "not_included.csv", "mibig_entries.csv", "locus_tag_coordinates.tsv", "locus_tags.txt.gz"):
            assert (loader.FOLDER / assembly / name).is_file(), (assembly, name)


@pytest.mark.parametrize("assembly", ASSEMBLIES)
def test_headers_are_the_documented_columns(assembly: str) -> None:
    assert loader.read_header(assembly, "clusters.csv") == loader.CLUSTER_COLUMNS
    assert loader.read_header(assembly, "compounds.csv") == loader.COMPOUND_COLUMNS
    assert loader.read_header(assembly, "not_included.csv") == loader.NOT_INCLUDED_COLUMNS
    assert loader.read_header(assembly, "mibig_entries.csv") == loader.ENTRY_COLUMNS
    assert loader.read_header(assembly, "locus_tag_coordinates.tsv", "\t") == loader.COORDINATE_COLUMNS
    assert set(BENCHMARK_COLUMNS) <= set(loader.CLUSTER_COLUMNS)


@pytest.mark.parametrize("assembly", ASSEMBLIES)
def test_counts_are_pinned(assembly: str) -> None:
    rows = loader.read_table(assembly, "clusters.csv")
    expected_clusters, expected_bounded, expected_reviewed = COUNTS[assembly]
    assert len(rows) == expected_clusters
    assert sum(r["evidence_class"] == "experimentally_bounded" for r in rows) == expected_bounded
    assert sum(r["curation_status"] == "reviewed" for r in rows) == expected_reviewed
    assert {r["cluster"] for r in rows if r["curation_status"] == "auto"} == NOT_YET_REVIEWED.get(assembly, set())
    assert len(loader.load_clusters(assembly, reviewed_only=True)) == expected_reviewed


@pytest.mark.parametrize("assembly", ASSEMBLIES)
def test_every_row_has_the_minimum_evidence(assembly: str) -> None:
    rows = loader.read_table(assembly, "clusters.csv")
    names = [r["cluster"] for r in rows]
    assert len(names) == len(set(names))
    for r in rows:
        where = (assembly, r["cluster"])
        assert r["curation_status"] in loader.CURATION_STATUSES, where
        assert r["evidence_class"] in loader.EVIDENCE_CLASSES, where
        assert loader.DOI_URL.fullmatch(r["primary_doi"]), where
        assert r["doi_check"].startswith(r["primary_doi"].removeprefix("https://doi.org/") + ": doi.org"), where
        assert r["organism_match"] in loader.ORGANISM_MATCHES, where
        assert r["locus_tag_basis"] in loader.LOCUS_TAG_BASES, where
        assert r["backbone_only"] in ("true", "false"), where
        assert r["locus_tags_complete"] in ("true", "false"), where
        tags = r["locus_tags"].split(";")
        assert tags and all(tags), where
        assert len(tags) == len(set(tags)) == int(r["n_genes"]), where
        assert int(r["start"]) <= int(r["end"]), where
        if r["evidence_class"] == "experimentally_bounded":
            assert loader.DOI_URL.fullmatch(r["boundary_doi"]), where
            assert "full texts not read" not in r["class_basis"], where
        else:
            assert r["boundary_doi"] == "", where
        if r["backbone_only"] == "true":
            assert len(tags) == 1, where
        for doi in filter(None, r["other_dois"].split(";")):
            assert loader.DOI_URL.fullmatch(doi), (where, doi)
        for acc in filter(None, r["mibig_accession"].split(";")):
            assert loader.MIBIG_ACCESSION.fullmatch(acc), (where, acc)
        if r["locus_tag_basis"] == "exact_protein_sequence":
            assert r["mibig_accession"], where
            assert int(r["mibig_proteins_mapped"]) == len(tags), where
            assert r["organism_match"] in ("strain", "species_level_strain_not_stated"), where
        else:
            # The gene set is not a MIBiG entry's: no count of the entry's proteins is the row's.
            assert r["mibig_proteins"] == r["mibig_proteins_mapped"] == r["unmapped_proteins"] == r["ambiguous_proteins"] == "", where
        assert (r["organism_match"] == "not_assessed") == (r["mibig_accession"] == ""), where
        if r["organism_match"] == "strain_by_sequence_record":
            assert r["locus_tag_basis"] == "literature_gene_names", where


@pytest.mark.parametrize("assembly", ASSEMBLIES)
def test_locus_tags_exist_and_coordinates_follow_them(assembly: str) -> None:
    annotation = loader.locus_tags(assembly)
    coords = loader.coordinates(assembly)
    used: set[str] = set()
    for r in loader.read_table(assembly, "clusters.csv"):
        where = (assembly, r["cluster"])
        tags = r["locus_tags"].split(";")
        backbone = [t for t in r["backbone_genes"].split(";") if t]
        assert set(tags) <= annotation, (where, sorted(set(tags) - annotation))
        assert set(backbone) <= set(tags), where
        assert {coords[t]["contig"] for t in tags} == {r["contig"]}, where
        assert min(int(coords[t]["cds_start"]) for t in tags) == int(r["start"]), where
        assert max(int(coords[t]["cds_end"]) for t in tags) == int(r["end"]), where
        used.update(tags)
    assert set(coords) == used


@pytest.mark.parametrize("assembly", ASSEMBLIES)
def test_a_row_drafted_from_the_literature_has_its_evidence_gene_by_gene(assembly: str) -> None:
    rows = [r for r in loader.read_table(assembly, "clusters.csv") if r["locus_tag_basis"] == "literature_gene_names"]
    genes = loader.literature_genes(assembly)
    if not rows:
        assert genes == [] and not (loader.FOLDER / assembly / "literature_genes.tsv").exists()
        return
    assert loader.read_header(assembly, "literature_genes.tsv", "\t") == loader.LITERATURE_GENE_COLUMNS
    annotation = loader.locus_tags(assembly)
    expected = {(r["cluster"], t) for r in rows for t in r["locus_tags"].split(";")}
    assert {(g["cluster"], g["locus_tag"]) for g in genes} == expected
    assert len(genes) == len(expected)
    references = {r["cluster"]: {r["primary_doi"], *filter(None, r["other_dois"].split(";"))} for r in rows}
    named = {r["cluster"]: set() for r in rows}
    for g in genes:
        where = (assembly, g["cluster"], g["locus_tag"])
        assert g["locus_tag"] in annotation, where
        assert g["gene"] and g["annotation_protein"] and g["uniprot_locus_names"], where
        assert loader.UNIPROT_ACCESSION.fullmatch(g["uniprot_accession"]), where
        cited = set(g["row_references_cited"].split(";"))
        assert cited and cited <= references[g["cluster"]], where
        assert g["sequence_check"] == "identical" or "aligned residues identical" in g["sequence_check"], where
        named[g["cluster"]].add(g["gene"])
    for r in rows:
        where = (assembly, r["cluster"])
        assert r["backbone_basis"] == "literature_gene_names", where
        assert r["backbone_genes"], where
        # A gene the annotation splits into two models has two locus tags: never more tags than that for the genes named.
        assert len(named[r["cluster"]]) <= int(r["n_genes"]) <= 2 * len(named[r["cluster"]]), where


def test_no_locus_tag_is_in_two_clusters_of_one_assembly_unless_the_entries_share_a_locus() -> None:
    for assembly in ASSEMBLIES:
        seen: dict[str, str] = {}
        for r in loader.read_table(assembly, "clusters.csv"):
            for t in r["locus_tags"].split(";"):
                assert t not in seen or seen[t] == r["cluster"], (assembly, t, seen[t], r["cluster"])
                seen[t] = r["cluster"]


@pytest.mark.parametrize("assembly", ASSEMBLIES)
def test_compounds_belong_to_clusters_and_keys_have_a_source(assembly: str) -> None:
    clusters = {r["cluster"] for r in loader.read_table(assembly, "clusters.csv")}
    compounds = loader.read_table(assembly, "compounds.csv")
    assert {c["cluster"] for c in compounds} == clusters
    for c in compounds:
        where = (assembly, c["cluster"], c["compound"])
        assert c["compound"], where
        if c["inchikey"]:
            assert loader.INCHIKEY.fullmatch(c["inchikey"]), where
            assert c["key_source"] in loader.KEY_SOURCES, where
        else:
            assert c["key_source"] == "", where
            assert c["note"], where


@pytest.mark.parametrize("assembly", ASSEMBLIES)
def test_every_mibig_entry_is_accounted_for(assembly: str) -> None:
    clusters = {r["cluster"]: set(filter(None, r["mibig_accession"].split(";"))) for r in loader.read_table(assembly, "clusters.csv")}
    entries = loader.read_table(assembly, "mibig_entries.csv")
    not_included = {r["mibig_accession"]: r for r in loader.read_table(assembly, "not_included.csv") if r["kind"] == "mibig_entry"}
    for e in entries:
        acc = e["mibig_accession"]
        if e["disposition"] == "not included":
            assert acc in not_included and not_included[acc]["reason"], (assembly, acc)
        else:
            assert acc in clusters[e["disposition"]], (assembly, acc)
    assert set(not_included) == {e["mibig_accession"] for e in entries if e["disposition"] == "not included"}
    for name, accessions in clusters.items():
        listed = {e["mibig_accession"] for e in entries if e["disposition"] == name}
        assert accessions == listed, (assembly, name)


@pytest.mark.parametrize("assembly", ASSEMBLIES)
def test_a_row_says_of_its_strain_what_its_mibig_entries_say(assembly: str) -> None:
    """A row repeats its entries' own statement of the organism; only a sequence record may say more than the entry does."""
    said = {e["mibig_accession"]: e["organism_match"] for e in loader.read_table(assembly, "mibig_entries.csv")}
    for r in loader.read_table(assembly, "clusters.csv"):
        of_entries = {said[a] for a in filter(None, r["mibig_accession"].split(";"))}
        if r["organism_match"] == "strain_by_sequence_record":
            assert of_entries and "strain" not in of_entries, (assembly, r["cluster"])
        elif of_entries:
            assert of_entries == {r["organism_match"]}, (assembly, r["cluster"])


def test_the_ibt_27055_penicillium_assembly_is_not_the_strain_of_the_mibig_entries() -> None:
    left_out = loader.read_table("GCF_028828025.1", "not_included.csv")
    assert left_out and all("Wisconsin 54-1255" in r["reason"] or r["organism_match"] == "other" for r in left_out)
    assert loader.read_table("GCF_028828025.1", "clusters.csv") == []


def test_a_row_reads_as_the_curated_holdout_script_reads_it() -> None:
    for assembly in ASSEMBLIES:
        for r in loader.read_table(assembly, "clusters.csv"):
            tags = tuple(r["locus_tags"].split(";"))
            backbone = tuple(t for t in tags if t in r["backbone_genes"])
            assert set(backbone) == {t for t in r["backbone_genes"].split(";") if t}
            assert int(r["start"]) <= int(r["end"])
    clusters = loader.load_clusters("GCF_000011425.1")
    assert Counter(c.evidence_class for c in clusters) == {"literature_gene_set": 20, "experimentally_bounded": 2}
    assert Counter(c.curation_status for c in clusters) == {"reviewed": 22}
    reviewed = loader.load_clusters("GCF_000011425.1", reviewed_only=True)
    assert len(reviewed) == 22 and all(c.reviewed for c in reviewed)


def test_a_row_not_yet_read_is_left_out_of_the_reviewed_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    """No committed row says ``auto`` today, so the filter is exercised on the real rows with one status changed in memory."""
    rows = loader.read_table("GCF_000226395.1", "clusters.csv")
    changed = [dict(r, curation_status="auto") if r["cluster"] == "penicillin" else r for r in rows]
    monkeypatch.setattr(loader, "read_table", lambda assembly, name, delimiter=",": changed)
    everything = loader.load_clusters("GCF_000226395.1")
    reviewed = loader.load_clusters("GCF_000226395.1", reviewed_only=True)
    assert len(everything) == len(rows) and [c.name for c in everything if not c.reviewed] == ["penicillin"]
    assert {c.name for c in everything} - {c.name for c in reviewed} == {"penicillin"}
