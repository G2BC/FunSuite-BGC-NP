"""T625: the positions of a MIBiG 5.0rc1 entry's genes, read from KnownClusterBlast 5.0's ``proteins.fasta`` and tied to the refhits proteins by sequence."""

from __future__ import annotations

import pytest

from funsuite_bgc_np.curated_bgc import mibig_positions as mp

HEADER = ">BGC0003307.1|c1|1211-2273|-|AAW03299.1|GliT|AAW03299.1"


def _write(path, records):
    path.write_text("".join(f"{header}\n{sequence}\n" for header, sequence in records), encoding="utf-8")
    return path


def test_a_real_header_is_read_in_every_field(tmp_path):
    genes = mp.read_kcb_proteins(_write(tmp_path / "p.fasta", [(HEADER, "MKV*"), (">BGC0003307.1|c1|2576-4147|+|SYN_2|GliF|SYN_2", "MAA")]))
    assert list(genes) == ["BGC0003307"]
    first, second = genes["BGC0003307"]
    assert (first.cluster, first.start, first.end, first.strand, first.protein_id, first.name, first.sequence) == ("c1", 1211, 2273, -1, "AAW03299.1", "GliT", "MKV")
    assert (second.strand, second.protein_id) == (1, "SYN_2")


@pytest.mark.parametrize("header", [">BGC0003307.1|c1|1211-2273|-|A|B", ">BGC0003307|c1|1-9|+|A|B|A", ">BGC0003307.1|c1|1-9|?|A|B|A", ">BGC0003307.1|c1|9-1|+|A|B|A", ">BGC0003307.1|c1|0-5|+|A|B|A"])
def test_a_header_that_is_not_the_format_stops_the_build(tmp_path, header):
    with pytest.raises(mp.KcbHeaderError):
        mp.read_kcb_proteins(_write(tmp_path / "p.fasta", [(header, "MK")]))


def _genes(*rows):
    return [mp.KcbGene("c1", s, e, st, pid, "n", seq) for s, e, st, pid, seq in rows]


def test_genes_are_tied_by_sequence_not_by_id_and_ordered_by_start():
    refs = [("E:P1.1", "AAA"), ("E:P2.1", "CCC")]
    positions, reason = mp.entry_positions(refs, _genes((500, 900, 1, "LT_2", "CCC"), (10, 400, -1, "LT_1", "AAA")))
    assert reason is None
    assert positions == [
        {"id": "E:P1.1", "start": 10, "end": 400, "strand": -1, "order": 1},
        {"id": "E:P2.1", "start": 500, "end": 900, "strand": 1, "order": 2},
    ]


def test_identical_sequences_go_to_the_same_id_first_then_to_the_earlier_gene():
    refs = [("E:B", "AAA"), ("E:A", "AAA")]
    positions, _ = mp.entry_positions(refs, _genes((10, 20, 1, "A", "AAA"), (30, 40, 1, "B", "AAA")))
    assert [(p["id"], p["start"]) for p in positions] == [("E:B", 30), ("E:A", 10)]
    positions, _ = mp.entry_positions([("E:X", "AAA"), ("E:Y", "AAA")], _genes((10, 20, 1, "A", "AAA"), (30, 40, 1, "B", "AAA")))
    assert [p["start"] for p in positions] == [10, 30]


def test_an_entry_that_cannot_be_placed_has_none_and_a_reason():
    refs = [("E:P1", "AAA")]
    assert mp.entry_positions(refs, []) == (None, mp.REASON_NO_RECORD)
    assert mp.entry_positions(refs, _genes((1, 9, 1, "x", "GGG"))) == (None, mp.REASON_NOT_TIED)
    assert mp.entry_positions([("E:P1", "AAA"), ("E:P2", "AAA")], _genes((1, 9, 1, "x", "AAA"))) == (None, mp.REASON_NOT_TIED)  # a gene is used once
    two = [mp.KcbGene("c1", 1, 9, 1, "a", "n", "AAA"), mp.KcbGene("c2", 1, 9, 1, "b", "n", "AAA")]
    assert mp.entry_positions(refs, two) == (None, mp.REASON_SEVERAL_CLUSTERS)


def test_the_summary_counts_what_has_positions_what_has_not_and_the_entries_whose_refhits_order_differs():
    refs = {"E1": [("E1:a", "AAA"), ("E1:b", "CCC")], "E2": [("E2:a", "AAA")], "E3": [("E3:a", "AAA")]}
    kcb = {"E1": _genes((50, 90, 1, "p", "AAA"), (10, 40, 1, "q", "CCC")), "E2": _genes((1, 9, 1, "p", "AAA"))}
    positions, summary = mp.build_positions(refs, kcb, ["E1", "E2", "E3", "E4"])  # E4 has no proteins: not counted
    assert sorted(positions) == ["E1", "E2"]
    assert summary["entries_with_positions"] == 2 and summary["entries_without_positions"] == 1 and summary["genes_with_positions"] == 3
    assert summary["without_by_reason"] == {mp.REASON_NO_RECORD: ["E3"]}
    assert summary["entries_whose_refhits_order_is_not_the_cluster_order"] == 1 and summary["basis"] == "kcb_data"
