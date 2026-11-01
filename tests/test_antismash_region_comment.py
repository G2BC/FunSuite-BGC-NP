"""T442 (audit C01): the fuzzy ``Orig. start :: <2273972`` of an antiSMASH region GenBank is read by every reader.

The GenBank is synthetic; only the comment block copies the shape antiSMASH 8.0.4 wrote for
``NC_007199.1.region004`` of the Af293 run (a region grown over a CASSIS subregion, so its start is partial).
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from Bio import SeqIO

from funsuite_bgc_np.antismash_region_comment import (
    AntismashRegionCommentError,
    parse_orig_coordinate,
    read_region_bounds,
)
from funsuite_bgc_np.chemical_structure import (
    antismash_region_lookup,
    antismash_region_origin,
    antismash_region_search,
    antismash_region_span,
)
from funsuite_bgc_np.consolidation.parsers.antismash import AntiSMASHParser
from funsuite_bgc_np.routing_evidence import read_region_evidence

_CDS_AT = (101, 400)  # 1-based inclusive, relative to the region file


def _region_gbk(path: Path, orig_lines: str) -> Path:
    comment = (
        "COMMENT     ##antiSMASH-Data-START##\n"
        "            Version             :: 8.0.4\n"
        "            Run date            :: 2026-10-22 16:51:32\n"
        "            NOTE :: This is a single region extracted from a larger record!\n"
        f"{orig_lines}"
        "            ##antiSMASH-Data-END##\n"
    )
    sequence = "atgc" * 250
    rows = [sequence[i : i + 60] for i in range(0, len(sequence), 60)]
    body = "".join(
        f"{1 + i * 60:>9} " + " ".join(row[j : j + 10] for j in range(0, len(row), 10)) + "\n"
        for i, row in enumerate(rows)
    )
    text = (
        "LOCUS       NC_007199.1             1000 bp    DNA     linear   CON 11-DEC-2025\n"
        "DEFINITION  Synthetic region.\nACCESSION   NC_007199\nVERSION     NC_007199.1\n"
        f"{comment}"
        "FEATURES             Location/Qualifiers\n"
        "     region          <1..1000\n"
        '                     /contig_edge="False"\n'
        '                     /region_number="4"\n'
        f"     CDS             {_CDS_AT[0]}..{_CDS_AT[1]}\n"
        '                     /locus_tag="AFUA_6G00010"\n'
        "ORIGIN\n" + body + "//\n"
    )
    path.write_text(text, encoding="utf-8")
    return path


FUZZY = "            Orig. start         :: <2273972\n            Orig. end           :: 2410042\n"


def test_fuzzy_start_is_read_by_every_reader(tmp_path: Path) -> None:
    gbk = _region_gbk(tmp_path / "NC_007199.1.region004.gbk", FUZZY)
    record = next(SeqIO.parse(str(gbk), "genbank"))
    bounds = read_region_bounds(record, gbk)
    assert bounds is not None
    assert (bounds.start, bounds.end, bounds.start_fuzzy, bounds.end_fuzzy) == (2273972, 2410042, True, False)
    assert antismash_region_origin(record, gbk) == 2273972
    assert antismash_region_span(gbk) == (2273973, 2410042)
    assert AntiSMASHParser._region_span(record, gbk) == (2273973, 2410042)
    # The routing evidence puts the CDS on the scaffold, not at its offset in the file (the C01 failure).
    cds = read_region_evidence(gbk).cds["AFUA_6G00010"]
    assert (cds.start, cds.end) == (2273972 + _CDS_AT[0], 2273972 + _CDS_AT[1])


def test_region_lookup_selects_the_fuzzy_region_by_overlap(tmp_path: Path) -> None:
    gbk = _region_gbk(tmp_path / "NC_007199.1.region004.gbk", FUZZY)
    bgc = SimpleNamespace(scaffold="NC_007199.1", max_start=2300000, max_end=2310000, tool_predictions=[])
    assert antismash_region_lookup(bgc, tmp_path) == (gbk.resolve(), None)  # type: ignore[arg-type]


def test_plain_and_missing_comments_are_unchanged(tmp_path: Path) -> None:
    plain = _region_gbk(
        tmp_path / "a.gbk", "            Orig. start         :: 9537\n            Orig. end           :: 110042\n"
    )
    assert antismash_region_span(plain) == (9538, 110042)
    bounds = read_region_bounds(next(SeqIO.parse(str(plain), "genbank")), plain)
    assert bounds is not None and not bounds.start_fuzzy and not bounds.end_fuzzy
    bare = _region_gbk(tmp_path / "b.gbk", "")
    assert antismash_region_span(bare) is None
    assert antismash_region_origin(next(SeqIO.parse(str(bare), "genbank")), bare) is None


@pytest.mark.parametrize(
    "lines",
    [
        "            Orig. start         :: about 5\n            Orig. end           :: 10\n",
        "            Orig. start         :: <>5\n            Orig. end           :: 10\n",
        "            Orig. start         :: 5\n            Orig. end           :: \n",
        "            Orig. start         :: 5\n",  # one key of the two
    ],
)
def test_an_unparseable_comment_raises_naming_the_file(tmp_path: Path, lines: str) -> None:
    gbk = _region_gbk(tmp_path / "NC_007199.1.region009.gbk", lines)
    with pytest.raises(AntismashRegionCommentError, match=r"NC_007199\.1\.region009\.gbk"):
        antismash_region_span(gbk)
    with pytest.raises(AntismashRegionCommentError, match=r"NC_007199\.1\.region009\.gbk"):
        read_region_evidence(gbk)  # never read from an origin of 0
    bgc = SimpleNamespace(scaffold="NC_007199.1", max_start=1, max_end=500, tool_predictions=[])
    region, why = antismash_region_lookup(bgc, tmp_path)  # type: ignore[arg-type]
    assert region is None and "NC_007199.1.region009.gbk" in str(why)


def test_parse_orig_coordinate() -> None:
    assert parse_orig_coordinate(" >120 ", "Orig. end") == (120, True)
    assert parse_orig_coordinate("120", "Orig. end") == (120, False)
    with pytest.raises(ValueError, match="unreadable"):
        parse_orig_coordinate("12.5", "Orig. end", "x.gbk")


# ------------------------------------------------------------------------------------------------------
# T631: the search says whether antiSMASH predicted nothing at the BGC's locus (the BGCs CHAMOIS is not run for)
# ------------------------------------------------------------------------------------------------------

PLAIN = "            Orig. start         :: 9537\n            Orig. end           :: 110042\n"


def _bgc(start: int, end: int, evidence: tuple[str, ...] = ("f-BGM", "CoreFinder"), scaffold: str = "NC_007199.1") -> SimpleNamespace:
    return SimpleNamespace(
        scaffold=scaffold,
        max_start=start,
        max_end=end,
        tool_predictions=[SimpleNamespace(tool_name=name, original_id=f"{name}_1") for name in evidence],
    )


def test_a_bgc_no_region_overlaps_is_proved_to_have_no_antismash_bgc(tmp_path: Path) -> None:
    _region_gbk(tmp_path / "NC_007199.1.region001.gbk", PLAIN)
    for found in (
        antismash_region_search(_bgc(200000, 300000), tmp_path),  # a region of its scaffold, elsewhere
        antismash_region_search(_bgc(1, 500, scaffold="NC_000001.1"), tmp_path),  # a scaffold with no region file
        antismash_region_search(_bgc(1, 500), tmp_path / "no-such-directory"),  # no antiSMASH output at all
    ):
        assert found.region is None and found.reason and found.antismash_predicted_nothing is True
    # the lookup keeps its two-part answer and its words
    assert antismash_region_lookup(_bgc(200000, 300000), tmp_path)[0] is None


def test_a_region_found_or_a_bgc_antismash_names_is_never_proved_absent(tmp_path: Path) -> None:
    gbk = _region_gbk(tmp_path / "NC_007199.1.region001.gbk", PLAIN)
    # inside a region antiSMASH wrote, though no antiSMASH evidence names it (a FunBGCeX-only BGC): the region exists
    found = antismash_region_search(_bgc(20000, 30000), tmp_path)
    assert found.region == gbk.resolve() and found.antismash_predicted_nothing is False
    # a BGC whose own antiSMASH evidence names a region: a file the tree lacks is a defect, not "antiSMASH predicted nothing"
    named = antismash_region_search(_bgc(200000, 300000, evidence=("antiSMASH_8", "f-BGM")), tmp_path)
    assert named.region is None and named.antismash_predicted_nothing is False
    assert antismash_region_search(_bgc(1, 500, evidence=("antiSMASH_8",), scaffold="NC_000001.1"), tmp_path).antismash_predicted_nothing is False
    assert antismash_region_search(_bgc(1, 500, evidence=("antiSMASH_8",)), tmp_path / "missing").antismash_predicted_nothing is False


def test_a_search_that_could_not_judge_is_never_proved_absent(tmp_path: Path) -> None:
    # an unreadable region header (T442) and a region with no span among several: nothing proves the locus empty
    _region_gbk(tmp_path / "NC_007199.1.region009.gbk", "            Orig. start         :: about 5\n            Orig. end           :: 10\n")
    assert antismash_region_search(_bgc(1, 500), tmp_path).antismash_predicted_nothing is False
    spanless = tmp_path / "spanless"
    spanless.mkdir()
    _region_gbk(spanless / "NC_007199.1.region001.gbk", "")
    _region_gbk(spanless / "NC_007199.1.region002.gbk", "")
    ambiguous = antismash_region_search(_bgc(1, 500), spanless)
    assert ambiguous.region is None and ambiguous.antismash_predicted_nothing is False
    # no directory given at all
    assert antismash_region_search(_bgc(1, 500), None).antismash_predicted_nothing is False
