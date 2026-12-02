"""Schema of the draft truth sets of the held-out genomes (``tests/benchmark/truth_sets/``).

Unit tier, no network and no genome: the tests read the committed files and check what a benchmark relies on. Every row is a draft
(``curation_status`` is ``auto``) with a class from the two allowed values, a DOI-shaped primary reference and at least one locus tag; every locus tag
exists in the committed list of the assembly's locus tags; the coordinates of a cluster are the minimum and maximum CDS extents of its tags; the files
carry the columns that ``tests/benchmark/curated_holdout_af293.py`` reads. The counts are pinned so that a change of a set is visible in review.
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

#: (clusters, experimentally_bounded) per assembly: pinned so that a change is a deliberate edit.
COUNTS = {
    "GCF_000011425.1": (19, 0),
    "GCF_000149615.1": (18, 1),
    "GCF_028828025.1": (0, 0),
    "GCF_000226395.1": (4, 0),
    "GCF_000240135.3": (10, 0),
    "GCF_000143535.2": (3, 0),
}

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
    expected_clusters, expected_bounded = COUNTS[assembly]
    assert len(rows) == expected_clusters
    assert sum(r["evidence_class"] == "experimentally_bounded" for r in rows) == expected_bounded


@pytest.mark.parametrize("assembly", ASSEMBLIES)
def test_every_row_has_the_minimum_evidence(assembly: str) -> None:
    rows = loader.read_table(assembly, "clusters.csv")
    names = [r["cluster"] for r in rows]
    assert len(names) == len(set(names))
    for r in rows:
        where = (assembly, r["cluster"])
        assert r["curation_status"] == "auto", where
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
    assert Counter(c.evidence_class for c in clusters) == {"literature_gene_set": 19}
    assert all(c.curation_status == "auto" for c in clusters)
