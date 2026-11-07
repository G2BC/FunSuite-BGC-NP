"""T564: Gene Prediction's host-genome models from NCBI at run time: the lookup, the placement, the lift and the gate (docs/gene_prediction.md §5a).

No test here reaches the network or runs minimap2 (the `network` test at the end does, and is an integration test). The NCBI answers are the
**recorded responses** of `tests/fixtures/ncbi/` (the layout of the run-time cache, with the `.meta.json` beside each file, 2026-10-30; see its
README), served by a stand-in `urlopen`; minimap2 and `gt` are stand-in programs that print the recorded PAF and the version lines, so the
placement, the lift, the gate and the report are the real ones.

The Starship of the main case is **not** in the repository: SSB000003.1 (39,936 bp, *Penicilliopsis zonata* CBS 506.65) is the reverse complement of
bases 11,998-51,933 of the RefSeq scaffold NW_019208946.1 of the recorded host, and the test rebuilds it from that scaffold and checks its sha256
against the `Sequence-SHA256` that Starbase wrote in the export.
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import stat
import urllib.error
import zipfile
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.consolidation.models import GenePredictionReport, HostModelsRecord
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import check_single_sequence_input
from funsuite_bgc_np.gene_prediction import host_models as hm
from funsuite_bgc_np.gene_prediction import minimap2 as mm
from funsuite_bgc_np.gene_prediction.gate import GateParameters
from funsuite_bgc_np.gene_prediction.host_lookup import (
    NoAnnotation,
    choose_annotation,
    host_sequences,
    is_accession,
    lookup_sources,
    rank_taxon_reports,
    read_hints,
    resolve_sequence,
)
from funsuite_bgc_np.gene_prediction.host_step import HostOptions, run_host_models
from funsuite_bgc_np.gene_prediction.lift import (
    alignment_map,
    choose_placements,
    lift_cds,
    parse_paf,
)
from funsuite_bgc_np.gene_prediction.ncbi_fetch import (
    NCBI_CACHE_DIR_VAR,
    NcbiFetcher,
    NcbiNotFound,
    NcbiUnavailable,
    ncbi_cache_dir,
    package_members,
)
from funsuite_bgc_np.gene_prediction.step import finish_step
from funsuite_bgc_np.ncbi_nuccore import NuccoreClient
from funsuite_bgc_np.reporting import TimeLimit

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "ncbi"
HOST = "GCF_001890105.1"
CONTIG = "NW_019208946.1"
#: What Starbase wrote as `Sequence-SHA256` of SSB000003.1 (the upper-case sequence).
STARBASE_SHA256 = "7f09ea5e8d70ada74bb0b9000acd7f2931afa6470a0f39c3598a6191849d3cfd"
PLACED_START, PLACED_END = 11_998, 51_933  # 1-based inclusive on the scaffold, minus strand


# --------------------------------------------------------------------------------------------------------------------
# Recorded responses and stand-ins


def recorded_routes() -> dict[str, Path]:
    """URL -> file of every recorded response (the `url` of each `.meta.json`)."""
    return {json.loads(meta.read_text())["url"]: meta.with_name(meta.name[: -len(".meta.json")]) for meta in FIXTURES.rglob("*.meta.json")}


#: The taxa of the recorded fixtures, added to the synthetic NCBI Taxonomy every unit test reads (``tests/taxon_testkit.py``) as ``(taxid, parent, rank, scientific name)``: the species and strains
#: the pinned 2026-10-01 snapshot places in one species each (read on 2026-11-07: taxon 1073090 is a strain of species 41063, as is the input's name). T587's host check resolves the species of
#: the input and of each assembly in this index through the real taxonomy code.
RECORDED_TAXA = (
    (41063, 17, "species", "Penicilliopsis zonata"),
    (1073090, 41063, "strain", "Penicilliopsis zonata CBS 506.65"),
    (254877, 17, "species", "Penicillium flavigenum"),
    (5082, 17, "species", "Penicillium roqueforti"),
)


@pytest.fixture(scope="module")
def recorded_taxonomy_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from taxon_testkit import write_taxonomy

    return write_taxonomy(tmp_path_factory.mktemp("recorded_taxdump"), RECORDED_TAXA)


@pytest.fixture(autouse=True)
def recorded_taxonomy(monkeypatch: pytest.MonkeyPatch, recorded_taxonomy_dir: Path) -> None:
    """Every run of this module resolves species in the synthetic index above, never an installed taxdump."""
    monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(recorded_taxonomy_dir))


class FakeResponse(io.BytesIO):
    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


class FakeNcbi:
    """A stand-in `urlopen`: serves the recorded responses by URL, answers 404 to a URL it does not know, and counts what was asked."""

    def __init__(self, routes: dict[str, bytes | Path] | None = None, *, error: Exception | None = None, status: dict[str, int] | None = None) -> None:
        self.routes = dict(routes if routes is not None else recorded_routes())
        self.error = error
        self.status = status or {}
        self.requests: list[tuple[str, dict[str, str]]] = []

    def __call__(self, request: Any, timeout: float | None = None) -> FakeResponse:
        url = request.full_url
        self.requests.append((url, dict(request.header_items())))
        if self.error is not None:
            raise self.error
        for fragment, code in self.status.items():
            if fragment in url:
                raise urllib.error.HTTPError(url, code, "stand-in", {}, None)  # type: ignore[arg-type]
        if url not in self.routes:
            raise urllib.error.HTTPError(url, 404, "not recorded", {}, None)  # type: ignore[arg-type]
        body = self.routes[url]
        return FakeResponse(body.read_bytes() if isinstance(body, Path) else body)


def fetcher_for(tmp_path: Path, opener: FakeNcbi | None = None, *, offline: bool = False, name: str = "cache", **kwargs: Any) -> NcbiFetcher:
    client = NuccoreClient(opener=opener or FakeNcbi(), sleep=lambda seconds: None, monotonic=lambda: 0.0, **kwargs)
    return NcbiFetcher(cache_dir=tmp_path / name, offline=offline, client=client)


def recorded_cache(tmp_path: Path, name: str = "cache") -> Path:
    """A copy of the recorded responses in the cache layout: a run with `--offline` replays them."""
    destination = tmp_path / name
    for part in ("datasets", "efetch"):
        shutil.copytree(FIXTURES / part, destination / part)
    return destination


@pytest.fixture(scope="module")
def contig() -> str:
    return str(SeqIO.read(str(FIXTURES / "efetch" / CONTIG / "fasta.whole.fa"), "fasta").seq).upper()


@pytest.fixture(scope="module")
def starship(contig: str) -> str:
    sequence = str(Seq(contig[PLACED_START - 1 : PLACED_END]).reverse_complement())
    assert hashlib.sha256(sequence.encode()).hexdigest() == STARBASE_SHA256  # the Starship Starbase exported, byte for byte
    return sequence


def starbase_genbank(path: Path, sequence: str, *, dblink: str | None, elements: dict[str, str], organism: str = "Penicilliopsis zonata", strain: str = "CBS 506.65") -> Path:
    """A one-record GenBank file with the `DBLINK Assembly:` line and the Starbase structured comment of an export (the sequence is the record's)."""
    comment: dict[str, str] = {"Accession": "SSB000003.1", "Host-Assembly": dblink or "Penfla1", "Host-Genome": "not recorded", "Genome-Source": "ncbi"}
    comment.update(elements)
    comment.update({"Taxonomy-Strain": strain, "Taxonomy-TaxID": "not written"})
    record = SeqRecord(Seq(sequence.lower()), id="SSB000003.1", name="SSB000003", description="Starship SSB000003.1, element-oriented sequence.")
    record.annotations.update({"molecule_type": "DNA", "organism": organism, "source": organism, "taxonomy": [], "structured_comment": {"Starbase-Data": comment}})
    if dblink:
        record.dbxrefs = [f"Assembly:{dblink}"]
    path.parent.mkdir(parents=True, exist_ok=True)
    SeqIO.write(record, str(path), "genbank")
    return path


CONTIG_ONLY_ROW = {"Element-Feature-001": f"row 9054: {CONTIG}:not recorded-not recorded(not recorded); boundaryType=not recorded; upDR=not recorded"}
COORDINATE_ROW = {"Element-Feature-001": f"row 9054: {CONTIG}:{PLACED_START}-{PLACED_END}(-); boundaryType=insert; upDR=.; downDR=."}


def stand_in_programs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, paf: Path | None, *, gt_exit: int = 0) -> Path:
    """The helper environment of minimap2 and GenomeTools, with stand-in programs: `minimap2` prints the recorded PAF (and records its command line),
    `gt` accepts or refuses a GFF3 with the exit status it is given. Both answer their version flags as the real programs do."""
    bin_dir = tmp_path / "minimap2_env" / "bin"
    bin_dir.mkdir(parents=True)
    argv = tmp_path / "minimap2.argv"
    (bin_dir / "minimap2").write_text(
        f'#!/bin/sh\nif [ "$1" = "--version" ]; then echo "{mm.MINIMAP2_RELEASE}"; exit 0; fi\necho "$@" > "{argv}"\ncat "{paf}"\n' if paf else "#!/bin/sh\nexit 3\n",
        encoding="utf-8",
    )
    (bin_dir / "gt").write_text(
        f'#!/bin/sh\nif [ "$1" = "--version" ]; then echo "gt (GenomeTools) {mm.GENOMETOOLS_VERSION}"; exit 0; fi\n'
        f'if [ "$1" = "gff3validator" ]; then {"exit 0" if gt_exit == 0 else "echo bad gff3 >&2; exit " + str(gt_exit)}; fi\nexit 2\n',
        encoding="utf-8",
    )
    for name in ("minimap2", "gt"):
        (bin_dir / name).chmod((bin_dir / name).stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv(mm.MINIMAP2_ENV_VAR, str(bin_dir.parent))
    return argv


RECORDED_PAF = FIXTURES / "minimap2" / "SSB000003.1_on_NW_019208946.1.paf"


def guard_of(path: Path):
    guard = check_single_sequence_input(path, TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"])
    assert guard.accepted, guard.messages()
    return guard


def run(tmp_path: Path, guard, *, opener: FakeNcbi | None = None, offline: bool = False, **options: Any):
    fetcher = fetcher_for(tmp_path, opener, offline=offline)
    return run_host_models(
        guard, tmp_path / "out", options=HostOptions(**options), cpus=1, limit=TimeLimit.start("gene_prediction"), fetcher=fetcher, progress=lambda message: None
    )


# --------------------------------------------------------------------------------------------------------------------
# The placement and the lift (pure)


def paf_line(*, strand: str = "+", query_length: int = 100, q: tuple[int, int] = (0, 100), target: str = "t1", target_length: int = 5000, t: tuple[int, int] = (1000, 1100), cigar: str = "100=", tp: str = "P") -> str:
    return "\t".join(["q", str(query_length), str(q[0]), str(q[1]), strand, target, str(target_length), str(t[0]), str(t[1]), "0", "0", "60", f"tp:A:{tp}", f"cg:Z:{cigar}"])


class TestPlacement:
    def test_the_recorded_real_paf_is_one_exact_full_length_placement(self) -> None:
        records = parse_paf(RECORDED_PAF.read_text())
        assert len(records) == 1 and records[0].strand == -1 and records[0].cigar == "39936="
        (placement,) = choose_placements(records, 39_936)
        assert (placement.target, placement.start, placement.end, placement.strand) == (CONTIG, PLACED_START, PLACED_END, -1)
        assert placement.identity == 1.0 and placement.mismatches == placement.inserted == placement.deleted == 0

    def test_the_full_length_identity_counts_identical_input_bases_over_the_whole_input(self) -> None:
        # 90 identical + 4 substituted + 6 inserted input bases, 3 host bases the input lacks: 90 / 100
        (placement,) = choose_placements(parse_paf(paf_line(cigar="40=2X10=3D50=6I", q=(0, 108), query_length=108, t=(1000, 1105))), 108)
        assert (placement.equal, placement.mismatches, placement.inserted, placement.deleted) == (100, 2, 6, 3)
        assert placement.identity == pytest.approx(100 / 108)
        # a partial alignment lowers it too: half of the input aligned
        (half,) = choose_placements(parse_paf(paf_line(cigar="50=", q=(0, 50), t=(1000, 1050))), 100)
        assert half.identity == 0.5

    def test_the_best_chain_wins_and_a_copy_elsewhere_is_counted_as_an_alternate(self) -> None:
        text = "\n".join(
            [
                paf_line(target="b", cigar="100=", t=(10, 110)),
                paf_line(target="a", cigar="60=1X39=", t=(10, 110)),
                paf_line(target="c", strand="-", cigar="100=", t=(10, 110), tp="S"),
            ]
        )
        placements = choose_placements(parse_paf(text), 100)
        assert [(p.target, p.strand) for p in placements] == [("b", 1), ("c", -1), ("a", 1)]  # identity 1.0, 1.0 (name order), 0.99
        assert [round(p.identity, 2) for p in placements] == [1.0, 1.0, 0.99]

    def test_a_supplementary_alignment_continues_a_chain_and_a_secondary_copy_does_not(self) -> None:
        text = "\n".join([paf_line(cigar="60=", q=(0, 60), t=(1000, 1060)), paf_line(cigar="40=", q=(60, 100), t=(1100, 1140), tp="S"), paf_line(cigar="60=", q=(0, 60), t=(3000, 3060), tp="S")])
        (placement,) = choose_placements(parse_paf(text), 100)
        assert placement.equal == 100 and placement.query_covered == 100 and (placement.target_start, placement.target_end) == (1000, 1140)

    @pytest.mark.parametrize(
        "line, message",
        [("a\tb", "columns"), (paf_line().replace("cg:Z:100=", "tp:A:P"), "cg:Z:"), (paf_line(cigar="100M"), "operation"), (paf_line(cigar="99="), "CIGAR spans")],
    )
    def test_a_paf_that_is_not_what_the_placement_needs_is_refused_with_the_reason(self, line: str, message: str) -> None:
        with pytest.raises(ValueError, match=message):
            parse_paf(line)


def amap_of(*lines: str):
    (placement,) = choose_placements(parse_paf("\n".join(lines)), 100)
    return alignment_map(placement)


class TestLift:
    def test_a_plus_gene_moves_by_the_offset(self) -> None:
        lifted = lift_cds([(1021, 1050), (1071, 1090)], 1, 0, amap_of(paf_line()))
        assert lifted is not None and lifted.segments == ((21, 50), (71, 90)) and lifted.strand == 1 and lifted.flags == () and lifted.first_phase == 0

    def test_a_minus_alignment_reverses_the_strand_and_the_coordinates(self) -> None:
        lifted = lift_cds([(1021, 1050), (1071, 1090)], 1, 0, amap_of(paf_line(strand="-")))
        # target base t (1-based) is input base 1100 - t + 1: 1021 -> 80, 1050 -> 51, 1071 -> 30, 1090 -> 11
        assert lifted is not None and lifted.segments == ((11, 30), (51, 80)) and lifted.strand == -1 and lifted.flags == ()
        minus = lift_cds([(1021, 1050)], -1, 1, amap_of(paf_line(strand="-")))
        assert minus is not None and minus.strand == 1 and minus.segments == ((51, 80),) and minus.first_phase == 1

    def test_a_deletion_inside_the_cds_is_flagged_and_shortens_the_segment(self) -> None:
        # the input lacks host bases 1031-1033 (query 30 =, 3 D, 67 = ... ) : the segment spans 1021-1050, 3 bases fewer on the input
        amap = amap_of(paf_line(cigar="30=3D67=", q=(0, 97), query_length=97, t=(1000, 1100)))
        lifted = lift_cds([(1021, 1050)], 1, 0, amap)
        assert lifted is not None and lifted.lift_indel_affected and lifted.deleted == 3 and lifted.segments == ((21, 47),) and "lift_indel_affected" in lifted.flags

    def test_an_insertion_between_cds_bases_is_flagged_and_lengthens_the_segment(self) -> None:
        amap = amap_of(paf_line(cigar="30=4I66=", q=(0, 100), query_length=100, t=(1000, 1096)))
        lifted = lift_cds([(1021, 1050)], 1, 0, amap)
        assert lifted is not None and lifted.lift_indel_affected and lifted.inserted == 1 and lifted.segments == ((21, 54),)

    def test_an_insertion_in_an_intron_or_outside_the_cds_is_not_inside_it(self) -> None:
        amap = amap_of(paf_line(cigar="55=4I41=", q=(0, 100), query_length=100, t=(1000, 1096)))
        lifted = lift_cds([(1021, 1050), (1061, 1090)], 1, 0, amap)
        assert lifted is not None and not lifted.lift_indel_affected and lifted.segments == ((21, 50), (65, 94))

    def test_a_substitution_inside_the_cds_is_flagged(self) -> None:
        lifted = lift_cds([(1021, 1050)], 1, 0, amap_of(paf_line(cigar="25=1X74=")))
        assert lifted is not None and lifted.lift_seq_mismatch and lifted.mismatches == 1 and lifted.flags == ("lift_seq_mismatch",)

    def test_an_end_cut_by_the_placed_span_is_clipped_and_the_phase_is_recomputed(self) -> None:
        # the input starts at host base 1011: a + gene at 1001-1030 loses its first 10 bases (5' end)
        amap = amap_of(paf_line(q=(0, 90), query_length=100, cigar="90=", t=(1010, 1100)))
        lifted = lift_cds([(1001, 1030)], 1, 0, amap)
        assert lifted is not None and lifted.clipped_5 and not lifted.clipped_3 and lifted.lost_5 == 10 and lifted.segments == ((1, 20),)
        assert lifted.first_phase == (0 - 10) % 3 == 2 and lifted.flags == ("clipped_end",)
        # the same gene on the minus strand loses its 3' end
        minus = lift_cds([(1001, 1030)], -1, 0, amap)
        assert minus is not None and minus.clipped_3 and not minus.clipped_5 and minus.lost_3 == 10 and minus.first_phase == 0

    def test_a_gene_outside_the_placed_span_is_not_lifted(self) -> None:
        assert lift_cds([(3000, 3100)], 1, 0, amap_of(paf_line())) is None
        assert lift_cds([(1, 100)], 1, 0, amap_of(paf_line())) is None

    def test_a_gap_between_two_alignments_of_the_chain_is_an_indel(self) -> None:
        text = [paf_line(cigar="40=", q=(0, 40), t=(1000, 1040)), paf_line(cigar="40=", q=(60, 100), t=(1060, 1100), tp="S")]
        lifted = lift_cds([(1031, 1070)], 1, 0, amap_of(*text))
        assert lifted is not None and lifted.lift_indel_affected and lifted.deleted == 20


# --------------------------------------------------------------------------------------------------------------------
# Judging a lifted model on the host and on the input


ATG_GENE = "ATG" + "GCT" * 8 + "AAA" * 4 + "TAA"  # 3 + 24 + 12 + 3 = 42 nt, protein MAAAAAAAAKKKK
PROTEIN = "M" + "A" * 8 + "K" * 4


def flank(length: int, base: str = "C") -> str:
    return base * length


def case(gene: str = ATG_GENE, *, host_strand: int = 1) -> tuple[str, int, int]:
    host = flank(100) + (gene if host_strand == 1 else str(Seq(gene).reverse_complement())) + flank(60)
    return host, 101, 100 + len(gene)


def transcript(start: int, end: int, strand: int = 1, protein: str | None = PROTEIN) -> hm.HostTranscript:
    return hm.HostTranscript("XP_1.1", "G1", "G1", "XP_1.1", strand, ((start, end),), 0, protein)


def judged(host: str, tr: hm.HostTranscript, input_sequence: str, *paf: str):
    (placement,) = choose_placements(parse_paf("\n".join(paf)), len(input_sequence))
    (model,) = hm.judge_transcripts(
        [tr], host_sequence=host, host_seqid="HOST.1", amap=alignment_map(placement), input_sequence=input_sequence, input_seqid="INPUT.1", host_source="refseq"
    )
    return model


class TestJudging:
    def paf(self, host: str, cigar: str | None = None, **kw: Any) -> str:
        defaults: dict[str, Any] = {"query_length": len(host), "q": (0, len(host)), "target_length": len(host), "t": (0, len(host)), "cigar": cigar or f"{len(host)}="}
        return paf_line(**{**defaults, **kw})

    def test_a_gene_intact_on_the_host_and_on_the_input_is_intact(self) -> None:
        host, start, end = case()
        model = judged(host, transcript(start, end), host, self.paf(host))
        assert model.intact and model.translation == "checked" and model.candidate is not None
        assert (model.candidate.start, model.candidate.end) == (start, end) and model.candidate.attributes["host_source"] == "refseq"

    def test_a_host_annotation_error_is_a_host_model_defect_with_the_gates_rule(self) -> None:
        host, start, end = case("CTG" + "GCT" * 8 + "AAA" * 4 + "TAA")  # no ATG
        model = judged(host, transcript(start, end, protein=None), host, self.paf(host))
        assert (model.category, model.rule) == (hm.CATEGORY_HOST_DEFECT, "no_start_codon") and not model.intact
        stop = "ATG" + "GCT" * 4 + "TAA" + "GCT" * 4 + "TAA"
        host2, s2, e2 = case(stop)
        assert judged(host2, transcript(s2, e2, protein=None), host2, self.paf(host2)).rule == "internal_stop"

    def test_a_substitution_that_breaks_the_gene_on_the_input_is_a_lift_artefact_never_a_host_error(self) -> None:
        host, start, end = case()
        broken = host[: start - 1 + 12] + "T" + host[start - 1 + 13 :]  # codon 5: GCT -> TCT ... make it a stop: GCT at 10-12 -> TAA needs 3 bases
        broken = host[: start - 1 + 9] + "TAA" + host[start - 1 + 12 :]
        cigar = f"{start - 1 + 9}=2X{len(host) - (start - 1 + 11)}="
        model = judged(host, transcript(start, end), broken, self.paf(host, cigar))
        assert model.category == hm.CATEGORY_LIFT_INDEL and model.rule == "internal_stop" and "lift_seq_mismatch" in model.flags
        assert model.host_verdict.intact and not model.input_verdict.intact  # type: ignore[union-attr]

    def test_the_end_of_the_input_cutting_a_gene_is_a_lift_clip_not_a_host_error(self) -> None:
        host, start, end = case()
        cut = host[: end - 2 - 13]  # the input ends 13 bases before the CDS ends, inside a codon of the AAA run, with room 0
        # the cut gene has no stop codon and the sequence is cut there: it is partial, so it is intact and clipped
        model = judged(host, transcript(start, end), cut, self.paf(host, f"{len(cut)}=", t=(0, len(cut)), q=(0, len(cut)), query_length=len(cut)))
        assert model.lift is not None and model.lift.clipped_3 and "clipped_end" in model.flags

    def test_a_clipped_start_that_leaves_room_is_rejected_as_lift_clipped(self) -> None:
        host, start, end = case()
        # the input begins 4 bases into the gene but carries 3 bases before: the 5' end is not at the sequence's end
        part = flank(3) + host[start - 1 + 4 : end + 60]
        model = judged(host, transcript(start, end), part, self.paf(host, f"{len(part) - 3}=", t=(start - 1 + 4, len(host)), q=(3, len(part)), query_length=len(part)))
        assert model.category == hm.CATEGORY_LIFT_CLIPPED and model.rule == "no_start_codon"

    def test_the_protein_ncbi_states_must_be_the_one_the_host_sequence_gives(self) -> None:
        host, start, end = case()
        wrong = judged(host, transcript(start, end, protein=PROTEIN[:-1] + "R"), host, self.paf(host))
        assert wrong.category == hm.CATEGORY_NCBI_TRANSLATION and wrong.translation == "mismatch"
        # a CDS with an exception is not compared
        flagged = hm.HostTranscript("XP_1.1", "G1", "G1", "XP_1.1", 1, ((start, end),), 0, PROTEIN[:-1] + "R", exception="ribosomal slippage")
        assert judged(host, flagged, host, self.paf(host)).intact
        # an alternative start codon is written M by NCBI where a plain translation reads L: only the first residue may differ
        assert hm.proteins_agree("LAAK", "MAAK") and not hm.proteins_agree("LAAK", "MAAR") and not hm.proteins_agree(None, "MAAK")

    def test_a_lift_that_gives_other_sequence_than_the_alignment_claims_is_caught_by_the_translation_check(self) -> None:
        host, start, end = case()
        other = host[: start - 1 + 6] + "GGG" + host[start - 1 + 9 :]  # codon 3 changed to Gly, the alignment still says all bases are identical
        model = judged(host, transcript(start, end), other, self.paf(host))
        assert model.category == hm.CATEGORY_LIFT_TRANSLATION and model.translation == "mismatch"

    def test_a_minus_strand_gene_on_a_minus_placement(self) -> None:
        host, start, end = case(host_strand=-1)
        flipped = str(Seq(host).reverse_complement())
        model = judged(host, transcript(start, end, strand=-1), flipped, self.paf(host, strand="-"))
        assert model.intact and model.candidate is not None and model.candidate.strand == 1
        assert (model.candidate.start, model.candidate.end) == (len(host) - end + 1, len(host) - start + 1)

    def test_a_transcript_with_no_base_on_the_input_is_outside_and_is_not_counted_as_lifted(self) -> None:
        host, start, end = case()
        # the placed span holds the whole CDS, but the input lacks all of it (a 100-base deletion): no CDS base has a counterpart
        deleted = judged(host, transcript(start, end), host[:50], self.paf(host[:50], "50=100D", t=(0, 150), target_length=len(host)))
        assert deleted.category == hm.CATEGORY_OUTSIDE and deleted.lift is None
        assert hm.counts([deleted])["models_lifted"] == 0 and hm.counts([deleted])["models_in_span"] == 1
        # a transcript beyond the placed span is not judged at all
        (placement,) = choose_placements(parse_paf(self.paf(host[:50], t=(0, 50), target_length=len(host))), 50)
        assert hm.judge_transcripts(
            [transcript(start, end)], host_sequence=host, host_seqid="H", amap=alignment_map(placement), input_sequence=host[:50], input_seqid="I", host_source="refseq"
        ) == []

    def test_the_counts_add_up(self) -> None:
        host, start, end = case()
        good = judged(host, transcript(start, end), host, self.paf(host))
        bad = judged(host, transcript(start, end, protein=PROTEIN[:-1] + "R"), host, self.paf(host))
        summary = hm.counts([good, bad])
        assert summary["models_lifted"] == 2 and summary["models_intact"] == 1 and summary["defects_by_reason"] == {"ncbi_translation_mismatch": 1}
        assert summary["translations_checked"] == 2 and summary["translation_mismatches"] == 1


# --------------------------------------------------------------------------------------------------------------------
# The recorded NCBI GenBank record


class TestRecordedGenBank:
    def test_the_refseq_window_gives_twenty_cds_in_the_scaffold_coordinates(self) -> None:
        text = (FIXTURES / "efetch" / CONTIG / "gbwithparts.1998-59253.gb").read_text()
        parsed, window = hm.transcripts_from_genbank(text, offset=1997)
        assert len(window) == 59_253 - 1_998 + 1 and len(parsed.transcripts) == 20 and parsed.left_out == {}
        first = parsed.transcripts[0]
        assert first.protein_id == "XP_022576562.1" and first.segments == ((8519, 8525), (12001, 12374)) and first.strand == 1 and first.ncbi_protein
        assert all(t.ncbi_protein and t.protein_id and t.locus_tag for t in parsed.transcripts)

    def test_a_pseudo_cds_a_two_strand_cds_and_a_cut_cds_are_left_out_and_counted(self) -> None:
        record = SeqRecord(Seq("ATG" + "GCT" * 20 + "TAA" + "C" * 200), id="X.1", name="X")
        record.annotations["molecule_type"] = "DNA"
        from Bio.SeqFeature import BeforePosition, CompoundLocation, FeatureLocation, SeqFeature

        record.features = [
            SeqFeature(FeatureLocation(0, 66, strand=1), type="CDS", qualifiers={"locus_tag": ["A"], "pseudo": [""]}),
            SeqFeature(CompoundLocation([FeatureLocation(0, 30, strand=1), FeatureLocation(40, 66, strand=-1)]), type="CDS", qualifiers={"locus_tag": ["B"]}),
            SeqFeature(FeatureLocation(BeforePosition(0), 66, strand=1), type="CDS", qualifiers={"locus_tag": ["C"]}),
            SeqFeature(FeatureLocation(0, 66, strand=1), type="CDS", qualifiers={"product": ["x"]}),
            SeqFeature(FeatureLocation(0, 66, strand=1), type="CDS", qualifiers={"locus_tag": ["D"], "protein_id": ["XP_9.1"], "translation": ["MAAA"]}),
            SeqFeature(FeatureLocation(0, 300, strand=1), type="gene", qualifiers={"locus_tag": ["D"]}),
        ]
        handle = io.StringIO()
        SeqIO.write(record, handle, "genbank")
        parsed, _ = hm.transcripts_from_genbank(handle.getvalue())
        assert [t.locus_tag for t in parsed.transcripts] == ["D"]
        assert parsed.left_out == {"pseudo CDS": 1, "CDS with no single strand": 1, "CDS cut by the fetched window": 1, "CDS with no locus_tag, gene or protein_id": 1}


# --------------------------------------------------------------------------------------------------------------------
# The cache, the records and the failures of the NCBI retrieval


DATASET_URL = "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/GCF_001890105.1/dataset_report"


class TestFetcher:
    def test_a_fetch_is_cached_recorded_and_read_again_without_a_request(self, tmp_path: Path) -> None:
        opener = FakeNcbi()
        first = fetcher_for(tmp_path, opener)
        report = first.dataset_report(HOST)
        assert report["accession"] == HOST and len(opener.requests) == 1
        (fetch,) = first.fetches
        assert (fetch.accession, fetch.kind, fetch.cached, fetch.url) == (HOST, "dataset_report", False, DATASET_URL)
        assert fetch.size_bytes == (FIXTURES / "datasets" / "dataset_report" / f"{HOST}.json").stat().st_size
        assert fetch.sha256 == hashlib.sha256((FIXTURES / "datasets" / "dataset_report" / f"{HOST}.json").read_bytes()).hexdigest()
        second = fetcher_for(tmp_path, opener)  # a new run, the same cache
        assert second.dataset_report(HOST) == report and len(opener.requests) == 1
        assert second.fetches[0].cached and second.fetches[0].retrieved_at == fetch.retrieved_at and second.fetches[0].sha256 == fetch.sha256

    def test_the_request_names_the_tool_and_sends_the_key_only_where_each_service_takes_it(self, tmp_path: Path) -> None:
        opener = FakeNcbi({**recorded_routes()})
        fetcher = fetcher_for(tmp_path, opener, api_key="SECRETKEY", email="me@example.org")
        fetcher.dataset_report(HOST)
        url, headers = opener.requests[0]
        assert "SECRETKEY" not in url and headers.get("Api-key") == "SECRETKEY" and headers["User-agent"] == "FunSuite-BGC-NP"
        assert "SECRETKEY" not in json.dumps([f.model_dump() for f in fetcher.fetches])
        efetch_url = fetcher.client.url(CONTIG, 1998, 59253, rettype="gbwithparts")
        assert "tool=FunSuite-BGC-NP" in efetch_url and "api_key=SECRETKEY" in efetch_url and "email=me%40example.org" in efetch_url

    def test_offline_reads_the_cache_and_names_what_it_lacks(self, tmp_path: Path) -> None:
        opener = FakeNcbi()
        cache = recorded_cache(tmp_path)
        offline = NcbiFetcher(cache_dir=cache, offline=True, client=NuccoreClient(opener=opener))
        assert offline.dataset_report(HOST)["accession"] == HOST and opener.requests == []
        with pytest.raises(NcbiUnavailable, match=r"offline: the dataset_report of GCF_000000000.1 is not in the cache"):
            offline.dataset_report("GCF_000000000.1")
        assert opener.requests == []

    def test_a_corrupt_cache_entry_is_fetched_again_online_and_refused_offline(self, tmp_path: Path) -> None:
        cache = recorded_cache(tmp_path)
        (cache / "datasets" / "dataset_report" / f"{HOST}.json").write_text("{}")
        with pytest.raises(NcbiUnavailable, match="offline"):
            NcbiFetcher(cache_dir=cache, offline=True, client=NuccoreClient(opener=FakeNcbi())).dataset_report(HOST)
        opener = FakeNcbi()
        assert NcbiFetcher(cache_dir=cache, client=NuccoreClient(opener=opener, sleep=lambda s: None)).dataset_report(HOST)["accession"] == HOST
        assert len(opener.requests) == 1

    def test_an_unreachable_network_is_a_loud_unavailable_with_the_reason_and_leaves_nothing_in_the_cache(self, tmp_path: Path) -> None:
        opener = FakeNcbi(error=urllib.error.URLError("Connection refused"))
        fetcher = fetcher_for(tmp_path, opener, attempts=2)
        with pytest.raises(NcbiUnavailable, match="did not answer .* after 2 attempts: <urlopen error Connection refused>"):
            fetcher.dataset_report(HOST)
        assert len(opener.requests) == 2 and fetcher.fetches == [] and not list((tmp_path / "cache").rglob("*.json"))

    def test_a_server_error_is_retried_and_a_missing_record_is_not_found(self, tmp_path: Path) -> None:
        busy = FakeNcbi(status={"dataset_report": 503})
        with pytest.raises(NcbiUnavailable, match="after 4 attempts"):
            fetcher_for(tmp_path, busy).dataset_report(HOST)
        assert len(busy.requests) == 4
        with pytest.raises(NcbiNotFound, match="GCF_000000000.1"):
            fetcher_for(tmp_path, FakeNcbi({})).dataset_report("GCF_000000000.1")

    def test_an_answer_that_is_not_what_was_asked_for_is_refused(self, tmp_path: Path) -> None:
        url = recorded_fetch_url("fasta.whole.fa")
        with pytest.raises(NcbiUnavailable, match="is not the contig_fasta"):
            fetcher_for(tmp_path, FakeNcbi({url: b"<html>maintenance</html>"})).efetch(CONTIG, "fasta")
        with pytest.raises(NcbiUnavailable, match="is empty"):
            fetcher_for(tmp_path, FakeNcbi({url: b""})).efetch(CONTIG, "fasta")

    def test_the_cache_directory_has_one_default_and_one_variable(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        assert ncbi_cache_dir() == Path.home() / ".cache" / "funsuite" / "ncbi"
        monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
        assert ncbi_cache_dir() == tmp_path / "xdg" / "funsuite" / "ncbi"
        monkeypatch.setenv(NCBI_CACHE_DIR_VAR, str(tmp_path / "chosen"))
        assert ncbi_cache_dir() == (tmp_path / "chosen").resolve()


class TestListingsAndVersions:
    def test_a_listing_with_several_pages_is_followed_and_each_page_is_a_recorded_fetch(self, tmp_path: Path) -> None:
        base = "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/GCA_000000009.1/sequence_reports?page_size=1000"
        routes = {
            base: json.dumps({"reports": [{"genbank_accession": "A.1", "length": 5}], "next_page_token": "tok en"}).encode(),
            base + "&page_token=tok%20en": json.dumps({"reports": [{"genbank_accession": "B.1", "length": 6}]}).encode(),
        }
        fetcher = fetcher_for(tmp_path, FakeNcbi(routes))
        reports = fetcher.sequence_reports("GCA_000000009.1")
        assert [r["genbank_accession"] for r in reports] == ["A.1", "B.1"] and [f.kind for f in fetcher.fetches] == ["sequence_report", "sequence_report"]

    def test_an_assembly_the_person_named_in_another_version_than_the_one_used_is_detected(self) -> None:
        from funsuite_bgc_np.gene_prediction.host_step import assembly_version_changed

        assert assembly_version_changed("GCA_023141305.1", "GCA_023141305.2")
        assert not assembly_version_changed("GCA_023141305.1", "GCA_023141305.1")
        assert not assembly_version_changed("GCA_023141305", "GCA_023141305.2")  # no version named: nothing to contradict
        assert not assembly_version_changed("GCA_001890105.1", "GCF_001890105.1")  # the RefSeq twin of the same assembly
        assert not assembly_version_changed("GCA_023141305.1", "GCA_000000001.1")


def recorded_fetch_url(name: str) -> str:
    return json.loads(next(FIXTURES.rglob(f"{name}.meta.json")).read_text())["url"]


# --------------------------------------------------------------------------------------------------------------------
# The lookup


def recorded_report(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / "datasets" / "dataset_report" / f"{name}.json").read_text())["reports"][0]


class TestLookup:
    def test_the_sources_are_tried_in_the_documented_order_and_a_portal_name_is_not_an_accession(self, tmp_path: Path) -> None:
        path = starbase_genbank(tmp_path / "x.gbk", "ACGT" * 50, dblink="GCA_023141305.1", elements={})
        hints = read_hints(path, "genbank", {"organism": "Penicillium roqueforti", "strain": None})
        assert hints.dblink == "GCA_023141305.1" and hints.strain == "CBS 506.65" and hints.organism == "Penicillium roqueforti"
        sources = lookup_sources(hints, option="gcf_001890105.1", sample_sheet=None)
        assert [(s.source, s.value, s.explicit) for s in sources] == [
            ("option", "GCF_001890105.1", True), ("sample_sheet", None, True), ("dblink", "GCA_023141305.1", False),
            ("starbase_comment", "GCA_023141305.1", False), ("organism_name", "Penicillium roqueforti", False),
        ]
        portal = starbase_genbank(tmp_path / "y.gbk", "ACGT" * 50, dblink=None, elements={}, organism="Penicillium flavigenum")
        comment = next(s for s in lookup_sources(read_hints(portal, "genbank", {"organism": "Penicillium flavigenum"})) if s.source == "starbase_comment")
        assert comment.value == "Penfla1" and "not an INSDC assembly accession" in (comment.problem or "")
        assert not is_accession("Penfla1") and is_accession("GCA_023141305") and is_accession("GCF_001890105.1")

    def test_the_element_rows_of_the_starbase_comment_are_read(self, tmp_path: Path) -> None:
        rows = {
            "Element-Feature-001": "row 570: penfla1_scaffold47:23760-56546(-); boundaryType=insert; upDR=.",
            "Element-Feature-002": "row 8829: penfla1_scaffold47:23760-56546(-); boundaryType=ref",
            "Element-Feature-003": "row 1: not recorded:not recorded-not recorded(not recorded); boundaryType=not recorded",
            "Element-Feature-004": f"row 9054: {CONTIG}:not recorded-not recorded(not recorded); dr=TACTA",
        }
        path = starbase_genbank(tmp_path / "x.gbk", "ACGT" * 50, dblink=None, elements=rows)
        elements = read_hints(path, "genbank").elements
        assert [(e.contig, e.begin, e.end, e.strand) for e in elements] == [("penfla1_scaffold47", 23760, 56546, -1), (None, None, None, None), (CONTIG, None, None, None)]
        assert elements[0].has_interval and not elements[2].has_interval

    def test_a_genbank_assembly_with_a_current_annotated_refseq_pair_uses_refseq(self, tmp_path: Path) -> None:
        chosen = choose_annotation(fetcher_for(tmp_path, FakeNcbi()), "GCA_001890105.1")
        assert (chosen.source, chosen.accession, chosen.requested) == ("refseq", HOST, "GCA_001890105.1")
        annotation = chosen.annotation()
        assert (annotation.pipeline, annotation.provider, annotation.release_date, annotation.paired_accession) == (
            "NCBI Eukaryotic Annotation Propagation Pipeline", "DOE Joint Genome Institute", "2017-10-03", "GCA_001890105.1"
        )

    def test_a_refseq_assembly_is_used_as_named_and_a_genbank_one_without_a_pair_uses_its_own_annotation(self, tmp_path: Path) -> None:
        assert choose_annotation(fetcher_for(tmp_path, FakeNcbi()), HOST).source == "refseq"
        genbank = choose_annotation(fetcher_for(tmp_path, FakeNcbi()), "GCA_023141305.1")
        assert genbank.source == "genbank" and genbank.annotation().name == "Annotation submitted by Utrecht University" and genbank.annotation().pipeline is None

    def test_an_assembly_with_no_annotation_and_one_that_does_not_exist(self, tmp_path: Path) -> None:
        bare = recorded_report("GCA_023141305.1")
        bare.pop("annotation_info")
        routes = {**recorded_routes(), DATASET_URL.replace(HOST, "GCA_000000001.1"): json.dumps({"reports": [bare]}).encode()}
        with pytest.raises(NoAnnotation, match="no annotation"):
            choose_annotation(fetcher_for(tmp_path, FakeNcbi(routes)), "GCA_000000001.1")
        with pytest.raises(NcbiNotFound):
            choose_annotation(fetcher_for(tmp_path, FakeNcbi({})), "GCA_000000002.1")

    def test_the_organism_search_ranks_the_same_strain_first_then_refseq_and_the_better_assembly(self) -> None:
        def report(accession: str, strain: str, *, level: str = "Scaffold", date: str = "2020-01-01", paired: str | None = None) -> dict[str, Any]:
            data: dict[str, Any] = {"accession": accession, "organism": {"infraspecific_names": {"strain": strain}}, "assembly_info": {"assembly_level": level, "release_date": date}}
            if paired:
                data["paired_accession"] = paired
            return data

        reports = [
            report("GCA_000000010.1", "OTHER 1", level="Complete Genome"),
            report("GCA_000000011.1", "IBT 14082", date="2017-03-24"),
            report("GCF_000000012.1", "OTHER 2"),
            report("GCA_000000013.1", "OTHER 3", paired="GCF_000000012.1"),
            report("GCA_000000014.1", "ibt14082", date="2021-01-01"),
        ]
        ranked = rank_taxon_reports(reports, strain="IBT14082", limit=3)
        assert [r["accession"] for r in ranked] == ["GCA_000000014.1", "GCA_000000011.1", "GCF_000000012.1"]
        assert [r["accession"] for r in rank_taxon_reports(reports, strain=None, limit=10)][:2] == ["GCF_000000012.1", "GCA_000000010.1"]  # the pair of the GCF is dropped
        assert rank_taxon_reports(reports, strain=None, limit=0) == []

    def test_a_starbase_contig_is_resolved_by_its_accession_name_or_chromosome(self) -> None:
        sequences = host_sequences(json.loads((FIXTURES / "datasets" / "sequence_report" / f"{HOST}.p1.json").read_text())["reports"], "refseq")
        by_refseq = resolve_sequence(CONTIG, sequences)
        assert by_refseq is not None and by_refseq.length == 59_253 and by_refseq.other_accession == "KV878371.1" and by_refseq.name == "ASPZOscaffold_43"
        assert resolve_sequence("KV878371.1", sequences) == by_refseq and resolve_sequence("ASPZOscaffold_43", sequences) == by_refseq
        assert resolve_sequence("NW_019208946", sequences) == by_refseq and resolve_sequence("penfla1_scaffold47", sequences) is None
        assert resolve_sequence("Un", sequences) is None and resolve_sequence("ASPZOscaffold_", sequences) is None and resolve_sequence("ASPZOscaffold_999", sequences) is None


# --------------------------------------------------------------------------------------------------------------------
# The whole step on the recorded host


class TestRecordedRefSeqHost:
    """SSB000003.1 on the RefSeq scaffold NW_019208946.1 of GCF_001890105.1."""

    def expected_models(self, contig: str) -> list[hm.HostTranscript]:
        parsed, _ = hm.transcripts_from_genbank((FIXTURES / "efetch" / CONTIG / "gbwithparts.1998-59253.gb").read_text(), offset=1997)
        return [t for t in parsed.transcripts if t.end >= PLACED_START and t.start <= PLACED_END]

    def check(self, result, starship: str, contig: str) -> None:
        record = result.record
        assert (record.status, record.source, record.annotation_source, record.assembly_accession, record.identified_by) == ("used", "ncbi", "refseq", HOST, "dblink")
        assert record.placement is not None and (record.placement.accession, record.placement.start, record.placement.end, record.placement.strand) == (CONTIG, PLACED_START, PLACED_END, -1)
        assert record.placement.identity == 1.0 and record.placement.method == "upstream:minimap2@2.31" and record.placement.alternate_placements == 0
        assert record.annotation is not None and record.annotation.pipeline == "NCBI Eukaryotic Annotation Propagation Pipeline"
        assert (record.models_in_span, record.models_lifted, record.models_intact) == (20, 20, 17)
        assert record.defects_by_reason == {"lift_clipped": 1, "no_start_codon": 1, "splice_site_class": 1}
        assert record.validation is not None and record.validation.ok and record.validation.version == mm.GENOMETOOLS_VERSION
        # the acceptance: every intact lifted model equals the NCBI model inside the placed interval, moved to the input, and translates to the NCBI protein
        by_id = {t.protein_id: t for t in self.expected_models(contig)}
        assert len(result.candidates) == 17
        for candidate in result.candidates:
            host = by_id[candidate.attributes["protein_id"]]
            assert candidate.strand == -host.strand  # the input lies on the minus strand of the scaffold
            assert sorted((PLACED_END - e + 1 + 0, PLACED_END - s + 1) for s, e in host.segments) == [(s.start, s.end) for s in candidate.segments]
        for model in result.lifted:
            if model.intact:
                assert model.translation == "checked" and model.input_verdict is not None and model.input_verdict.protein == model.transcript.ncbi_protein.rstrip("*")  # type: ignore[union-attr]

    def test_the_contig_route_lifts_the_refseq_models_and_replays_offline(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str, contig: str) -> None:
        argv = stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        gbk = starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=HOST, elements=CONTIG_ONLY_ROW)
        guard = guard_of(gbk)
        opener = FakeNcbi()
        result = run(tmp_path, guard, opener=opener)
        self.check(result, starship, contig)
        assert result.record.placement.route == "contig"  # type: ignore[union-attr]
        assert [(f.kind, f.cached) for f in result.record.fetches] == [("dataset_report", False), ("sequence_report", False), ("contig_fasta", False), ("region_genbank", False)]
        requested = argv.read_text().split()
        assert requested[:8] == ["-x", "asm5", "-c", "--eqx", "--cs", "-N", "50", "--secondary=yes"] and requested[8:10] == ["-t", "1"]
        assert result.run.state == "answered" and result.run.role == "host_curation" and result.run.genes_called == 20
        assert [a.outcome for a in result.record.lookup] == ["not_given", "not_given", "used"]
        # the files
        out = tmp_path / "out"
        assert (out / "host_model_defects.tsv").read_text().splitlines()[0].startswith("category\trule\tcandidate_id")
        assert len((out / "host_model_defects.tsv").read_text().splitlines()) == 4  # the header and the three defects
        assert (out / "host_models" / "host_models.gff3").read_text().startswith("##gff-version 3\n##sequence-region SSB000003.1 1 39936")
        # a second run, offline, from the cache the first one wrote, gives the same answer without a request
        again_opener = FakeNcbi({})
        again = run(tmp_path, guard, opener=again_opener, offline=True)
        assert again_opener.requests == [] and again.record.offline and all(f.cached for f in again.record.fetches)
        assert (again.record.models_lifted, again.record.models_intact, again.record.defects_by_reason) == (20, 17, result.record.defects_by_reason)

    def test_the_coordinates_route_fetches_only_a_window_of_the_scaffold(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str, contig: str) -> None:
        # the target of this route is the window 1,998-59,253 of the scaffold: minimap2's coordinates are the real placement minus 1,997
        window_paf = tmp_path / "window.paf"
        window_paf.write_text(RECORDED_PAF.read_text().replace(f"{CONTIG}\t59253\t11997\t51933", f"{CONTIG}:1998-59253\t57256\t10000\t49936"))
        stand_in_programs(tmp_path, monkeypatch, window_paf)
        guard = guard_of(starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=HOST, elements=COORDINATE_ROW))
        result = run(tmp_path, guard, opener=FakeNcbi())
        assert result.record.placement is not None and result.record.placement.route == "coordinates"
        assert [f.kind for f in result.record.fetches] == ["dataset_report", "sequence_report", "region_genbank"]  # no whole contig
        assert (result.record.placement.start, result.record.placement.end) == (PLACED_START, PLACED_END)
        assert (result.record.models_lifted, result.record.models_intact) == (20, 17)

    def test_the_assembly_route_reads_the_same_models_from_a_datasets_package(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str, contig: str) -> None:
        """A package made by the test from the recorded scaffold and its GenBank models: the GFF3 and protein readers give the same models as the
        GenBank reader (the real Datasets packages are exercised by the live check of the card)."""
        parsed, _ = hm.transcripts_from_genbank((FIXTURES / "efetch" / CONTIG / "gbwithparts.1998-59253.gb").read_text(), offset=1997)
        gff = ["##gff-version 3"]
        for t in parsed.transcripts:
            sign = "+" if t.strand == 1 else "-"
            gff.append(f"{CONTIG}\tRefSeq\tgene\t{t.start}\t{t.end}\t.\t{sign}\t.\tID=gene-{t.gene_id};Name={t.gene_id};locus_tag={t.gene_id}")
            gff.append(f"{CONTIG}\tRefSeq\tmRNA\t{t.start}\t{t.end}\t.\t{sign}\t.\tID=rna-{t.protein_id};Parent=gene-{t.gene_id}")
            order = list(t.segments) if t.strand == 1 else list(reversed(t.segments))
            phase = t.first_phase
            for start, end in order:
                gff.append(f"{CONTIG}\tProtein Homology\tCDS\t{start}\t{end}\t.\t{sign}\t{phase}\tID=cds-{t.protein_id};Parent=rna-{t.protein_id};Name={t.protein_id};locus_tag={t.gene_id};protein_id={t.protein_id}")
                phase = (3 - ((end - start + 1 - phase) % 3)) % 3
        proteins = "".join(f">{t.protein_id} hypothetical protein [Penicilliopsis zonata]\n{t.ncbi_protein}\n" for t in parsed.transcripts)
        package = tmp_path / "package.zip"
        with zipfile.ZipFile(package, "w") as bundle:
            base = f"ncbi_dataset/data/{HOST}"
            bundle.writestr(f"{base}/{HOST}_Aspzo1_genomic.fna", f">{CONTIG} Penicilliopsis zonata CBS 506.65 scaffold\n{contig}\n")
            bundle.writestr(f"{base}/genomic.gff", "\n".join(gff) + "\n")
            bundle.writestr(f"{base}/protein.faa", proteins)
            bundle.writestr("ncbi_dataset/data/assembly_data_report.jsonl", "{}\n")
        assert set(package_members(package)) == {"genome", "gff3", "proteins"}
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        guard = guard_of(starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=HOST, elements={}))
        routes = {**recorded_routes()}
        routes[f"https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/{HOST}/download?include_annotation_type=GENOME_FASTA&include_annotation_type=GENOME_GFF&include_annotation_type=PROT_FASTA&hydrated=FULLY_HYDRATED&filename={HOST}.zip"] = package
        result = run(tmp_path, guard, opener=FakeNcbi(routes))
        assert result.record.placement is not None and result.record.placement.route == "assembly"
        self.check(result, starship, contig)
        assert [f.kind for f in result.record.fetches] == ["dataset_report", "sequence_report", "genome_package"]

    def test_a_placement_below_the_accepted_identity_is_placement_failed_and_a_wrong_input_is_never_placed(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        paf = tmp_path / "half.paf"
        paf.write_text(paf_line(query_length=39_936, q=(0, 20_000), target=CONTIG, target_length=59_253, t=(11_997, 31_997), cigar="20000=", strand="-") + "\n")
        stand_in_programs(tmp_path, monkeypatch, paf)
        guard = guard_of(starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=HOST, elements=CONTIG_ONLY_ROW))
        result = run(tmp_path, guard, opener=FakeNcbi())
        assert result.record.status == "placement_failed" and result.candidates == () and result.record.placement is None
        assert result.run.state == "failed" and "placement_failed" in result.run.reasons[0].reason
        attempt = next(a for a in result.record.lookup if a.source == "dblink")
        assert attempt.outcome == "placement_failed" and "identity >= 0.99" in (attempt.reason or "")
        assert result.record.lookup[-1].source == "organism_name"  # the lookup went on to the organism name, which NCBI (the recording) has nothing for

    def test_the_step_degrades_when_ncbi_cannot_be_reached_or_offline_lacks_the_cache(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        guard = guard_of(starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=HOST, elements=CONTIG_ONLY_ROW))
        down = FakeNcbi(error=urllib.error.URLError("Network is unreachable"))
        unreachable = run_host_models(
            guard, tmp_path / "out1", options=HostOptions(), cpus=1, limit=TimeLimit.start("gene_prediction"),
            fetcher=NcbiFetcher(cache_dir=tmp_path / "empty", client=NuccoreClient(opener=down, sleep=lambda s: None, attempts=2)), progress=lambda m: None,
        )
        assert unreachable.record.status == "unavailable" and "Network is unreachable" in (unreachable.record.reason or "")
        assert len(down.requests) == 2  # an outage stops the lookup: the organism name is not tried against a network that is down
        assert [a.outcome for a in unreachable.record.lookup if a.value] == ["unavailable"]
        offline = run(tmp_path / "other", guard, opener=FakeNcbi({}), offline=True)
        assert offline.record.status == "unavailable" and offline.record.offline and "offline" in (offline.record.reason or "")
        for result in (unreachable, offline):
            assert result.run.state == "failed" and result.candidates == () and result.record.reason


class TestExplicitHostAndValidation:
    def input(self, tmp_path: Path, starship: str):
        return guard_of(starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=HOST, elements=CONTIG_ONLY_ROW))

    def test_a_host_the_person_names_is_final_whether_it_is_missing_or_not_an_accession(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        guard = self.input(tmp_path, starship)
        missing = run(tmp_path / "a", guard, opener=FakeNcbi(), host_assembly="GCF_000000001.1")
        assert missing.record.status == "no_host" and missing.run.state == "failed"  # asked for, so a failure: the step is degraded
        assert [(a.source, a.outcome) for a in missing.record.lookup] == [("option", "not_found")]  # the DBLINK was not tried instead
        portal = run(tmp_path / "b", guard, opener=FakeNcbi(), host_assembly="Penfla1")
        assert [(a.source, a.outcome) for a in portal.record.lookup] == [("option", "not_an_accession")] and portal.run.state == "failed"
        named = run(tmp_path / "c", guard, opener=FakeNcbi(), host_assembly=HOST.lower())
        assert named.record.status == "used" and named.record.identified_by == "option" and named.record.requested == HOST

    def test_a_lookup_that_finds_no_host_on_its_own_is_not_a_failure(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        guard = guard_of(starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=None, elements={}))
        result = run(tmp_path, guard, opener=FakeNcbi({}))
        assert result.record.status == "no_host" and "no host assembly could be identified" in (result.record.reason or "")
        assert result.candidates == () and (tmp_path / "out" / "host_model_defects.tsv").is_file()
        # T653: the run asked for host models, so the answer is said with the reason, never "not requested"
        assert result.run.state == "answered" and result.run.note.startswith("no host-genome models were used (no_host: no host assembly could be identified")

    def test_an_assembly_without_annotation_is_no_annotation(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        bare = recorded_report("GCA_023141305.1")
        bare.pop("annotation_info")
        routes = {**recorded_routes(), DATASET_URL.replace(HOST, "GCA_000000001.1"): json.dumps({"reports": [bare]}).encode()}
        result = run(tmp_path, self.input(tmp_path, starship), opener=FakeNcbi(routes), host_assembly="GCA_000000001.1")
        assert result.record.status == "no_annotation" and result.run.state == "failed"

    def test_a_gff3_the_validator_refuses_makes_the_host_unavailable_with_its_message(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF, gt_exit=1)
        result = run(tmp_path, self.input(tmp_path, starship), opener=FakeNcbi())
        assert result.record.status == "unavailable" and "gt gff3validator" in (result.record.reason or "") and "bad gff3" in (result.record.reason or "")
        assert result.record.validation is not None and not result.record.validation.ok and result.candidates == () and result.run.state == "failed"
        assert result.record.models_intact is None  # the record is coherent: an unusable host has no intact model

    def test_an_older_record_without_the_new_fields_still_loads(self) -> None:
        old = {"source": "ncbi", "status": "used", "placement": {"route": "minimap2", "identity": 0.99}, "fetches": [{"url": "https://example.org/x", "cached": False}]}
        record = HostModelsRecord.model_validate(old)
        assert record.lookup == [] and record.annotation is None and record.placement is not None and record.placement.parameters == [] and record.fetches[0].kind is None
        with pytest.raises(ValueError, match="exceeds"):
            HostModelsRecord(source="ncbi", status="used", models_lifted=1, models_intact=2)
        with pytest.raises(ValueError, match="no intact model"):
            HostModelsRecord(source="ncbi", status="unavailable", models_intact=1)


class TestStepReport:
    def predictor(self, state: str = "answered"):
        from funsuite_bgc_np.consolidation.models import GenePredictionMember, GenePredictorRun, StepStatusReason

        member = GenePredictionMember(tool="geneml", label="geneML", role="predictor", installed=True, run=True)
        reasons = [] if state == "answered" else [StepStatusReason(reason="boom", count=1)]
        return member, GenePredictorRun(tool="geneml", label="geneML", role="predictor", state=state, required=True, reasons=reasons, method="upstream:geneml@1.3.2", genes_called=0)

    def test_the_host_block_joins_the_report_and_an_unavailable_host_degrades_the_step(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        guard = guard_of(starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=HOST, elements=CONTIG_ONLY_ROW))
        member, run_record = self.predictor()
        good = run(tmp_path, guard, opener=FakeNcbi())
        out = tmp_path / "out"
        outcome = finish_step(guard, out, sample_id="SSB000003.1", strategy="geneml", members=[member], runs=[run_record], candidates=[], labels={}, host=good)
        report = GenePredictionReport.model_validate_json((out / "gene_prediction.json").read_text())
        assert report.host_models is not None and report.host_models.status == "used" and report.policy_version == TOOL_DEFAULTS["gene_prediction"]["policy_version"]
        assert [m.tool for m in report.strategy_members] == ["geneml", "host_models"] and report.predictors[-1].role == "host_curation"
        assert outcome.report.step_status is not None and outcome.report.step_status.level == "complete"
        assert "host_defects" in report.metadata["outputs"] and report.metadata["outputs"]["host_gff3"]["file"] == "host_models/host_models.gff3"
        assert (out / "host_model_defects.tsv").is_file()
        # unavailable: a supporting tool failed, so the step is degraded and says why
        bad = run(tmp_path / "off", guard, opener=FakeNcbi({}), offline=True)
        degraded = finish_step(guard, tmp_path / "off" / "out", sample_id="SSB000003.1", strategy="geneml", members=[member], runs=[run_record], candidates=[], labels={}, host=bad)
        assert degraded.report.step_status is not None and degraded.report.step_status.level == "degraded"
        assert "host_models: unavailable" in degraded.report.step_status.summary or any("unavailable" in r.reason for t in degraded.report.step_status.tools for r in t.reasons)
        assert degraded.report.host_models is not None and degraded.report.host_models.status == "unavailable"
        # a later run that asks for no host removes the host files of the earlier one
        finish_step(guard, out, sample_id="SSB000003.1", strategy="geneml", members=[member], runs=[run_record], candidates=[], labels={})
        assert not (out / "host_model_defects.tsv").exists() and not (out / "host_models").exists()
        assert GenePredictionReport.model_validate_json((out / "gene_prediction.json").read_text()).host_models is None


class TestHostModelsFile:
    GFF = "##gff-version 3\n{r}\tuser\tgene\t{s}\t{e}\t.\t+\t.\tID=g1\n{r}\tuser\tmRNA\t{s}\t{e}\t.\t+\t.\tID=t1;Parent=g1\n{r}\tuser\tCDS\t{s}\t{e}\t.\t+\t0\tID=c1;Parent=t1\n"

    def test_a_model_file_is_judged_by_the_gate_and_is_a_user_supplied_source_without_a_sidecar(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        stand_in_programs(tmp_path, monkeypatch, None)
        sequence = flank(100) + ATG_GENE + flank(60) + "CTG" + "GCT" * 5 + "TAA" + flank(60)
        fasta = tmp_path / "in" / "X.1.fasta"
        fasta.parent.mkdir()
        fasta.write_text(f">X.1\n{sequence}\n")
        models = tmp_path / "elsewhere" / "host.gff3"
        models.parent.mkdir()
        bad_start = 100 + len(ATG_GENE) + 60 + 1
        models.write_text(self.GFF.format(r="X.1", s=101, e=100 + len(ATG_GENE)) + self.GFF.format(r="X.1", s=bad_start, e=bad_start + 3 + 15 + 3 - 1).replace("ID=g1", "ID=g2").replace("ID=t1", "ID=t2").replace("Parent=g1", "Parent=g2").replace("ID=c1", "ID=c2").replace("Parent=t1", "Parent=t2").replace("##gff-version 3\n", ""))
        result = run(tmp_path, guard_of(fasta), host_models_file=models, offline=True)
        record = result.record
        assert (record.source, record.status, record.annotation_source, record.identified_by) == ("file", "used", "user_supplied", "file")
        assert (record.models_lifted, record.models_intact, record.defects_by_reason) == (None, 1, {"no_start_codon": 1}) or record.models_intact == 1
        assert [a.source for a in record.lookup] == ["file"] and record.placement is None and record.fetches == []
        assert len(result.candidates) == 1 and result.candidates[0].attributes["host_source"] == "user_supplied"

    def test_the_provenance_sidecar_names_the_source_tier(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        stand_in_programs(tmp_path, monkeypatch, None)
        fasta = tmp_path / "in" / "X.1.fasta"
        fasta.parent.mkdir()
        fasta.write_text(f">X.1\n{flank(100) + ATG_GENE + flank(60)}\n")
        models = tmp_path / "host.gff3"
        models.write_text(self.GFF.format(r="X.1", s=101, e=100 + len(ATG_GENE)))
        (tmp_path / "host.gff3.provenance.json").write_text(json.dumps({"annotation_source": "refseq", "assembly_accession": "GCF_000000000.1", "annotation_name": "Annotation x", "release_date": "2026-01-01"}))
        record = run(tmp_path, guard_of(fasta), host_models_file=models).record
        assert (record.annotation_source, record.assembly_accession, record.annotation_release) == ("refseq", "GCF_000000000.1", "2026-01-01")
        assert record.annotation is not None and record.annotation.name == "Annotation x"

    def test_a_missing_file_is_unavailable_and_a_gff3_beside_the_sequence_is_still_refused(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        stand_in_programs(tmp_path, monkeypatch, None)
        fasta = tmp_path / "in" / "X.1.fasta"
        fasta.parent.mkdir()
        fasta.write_text(f">X.1\n{flank(100) + ATG_GENE + flank(60)}\n")
        missing = run(tmp_path, guard_of(fasta), host_models_file=tmp_path / "nope.gff3")
        assert missing.record.status == "unavailable" and missing.run.state == "failed"
        (fasta.parent / "X.1.gff3").write_text(self.GFF.format(r="X.1", s=101, e=142))
        refused = check_single_sequence_input(fasta, 1_000_000)
        assert not refused.accepted and [r.code for r in refused.refusals] == ["existing_gene_models"]


class TestCommand:
    """`funsuite host-models`, replayed offline from the recorded cache: no network, the stand-in programs only."""

    @pytest.fixture(autouse=True)
    def taxdump_is_ready(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The command verifies the taxonomy (T587) as it verifies minimap2; the synthetic index has no pinned manifest, so only that verification is stood in for (the lookups read the index itself)."""
        from funsuite_bgc_np import cli

        real = cli.ensure_tool_ready
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, *args, **kwargs: None if tool == "taxdump" else real(tool, *args, **kwargs))

    def argv(self, tmp_path: Path, gbk: Path, *extra: str) -> list[str]:
        return ["host-models", "--assembly", str(gbk), "--output-dir", str(tmp_path / "result"), "--log-dir", str(tmp_path / "logs"), "--cpus", "1", *extra]

    def test_the_command_writes_the_files_and_exits_0_on_the_recorded_host(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], starship: str) -> None:
        from funsuite_bgc_np.cli import main

        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        monkeypatch.setenv(NCBI_CACHE_DIR_VAR, str(recorded_cache(tmp_path)))
        gbk = starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=HOST, elements=CONTIG_ONLY_ROW)
        assert main(self.argv(tmp_path, gbk, "--offline")) == 0
        result = tmp_path / "result"
        summary = json.loads((result / "host_models" / "host_models.json").read_text())
        assert summary["host_models"]["status"] == "used" and summary["host_models"]["offline"] and summary["run"]["state"] == "answered"
        assert (summary["host_models"]["models_lifted"], summary["host_models"]["models_intact"]) == (20, 17)
        assert (result / "host_model_defects.tsv").is_file() and (result / "host_models" / "host_models.gff3").is_file() and (result / "host_models" / "lifted.tsv").is_file()
        assert "Host-genome models" in capsys.readouterr().out

    def test_the_command_exits_1_loudly_when_offline_lacks_the_cache_and_2_on_a_usage_error(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], starship: str) -> None:
        from funsuite_bgc_np.cli import main

        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        monkeypatch.setenv(NCBI_CACHE_DIR_VAR, str(tmp_path / "empty-cache"))
        gbk = starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=HOST, elements=CONTIG_ONLY_ROW)
        assert main(self.argv(tmp_path, gbk, "--offline")) == 1
        err = capsys.readouterr().err
        assert "host_models: unavailable" in err and "offline" in err
        assert json.loads((tmp_path / "result" / "host_models" / "host_models.json").read_text())["host_models"]["status"] == "unavailable"
        with pytest.raises(SystemExit) as raised:
            main(["host-models", "--output-dir", str(tmp_path / "r2")])
        assert raised.value.code == 2

    def test_the_command_refuses_a_missing_tool_before_it_starts(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        from funsuite_bgc_np.cli import main

        gbk = starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, dblink=HOST, elements=CONTIG_ONLY_ROW)
        with pytest.raises(RuntimeError, match="Tool 'minimap2' failed pre-flight verification"):
            main(self.argv(tmp_path, gbk, "--offline"))
        assert not (tmp_path / "result" / "host_models").exists()


class TestSetupAndNames:
    def test_the_environment_spec_pins_both_programs_and_the_names_agree(self) -> None:
        import yaml

        env = yaml.safe_load((Path(__file__).resolve().parents[1] / mm.MINIMAP2_ENV_FILE).read_text())
        assert env["name"] == mm.MINIMAP2_ENV_NAME == "funsuite-minimap2" and env["channels"] == ["conda-forge", "bioconda"]
        assert env["dependencies"] == [f"minimap2={mm.MINIMAP2_VERSION}", f"genometools-genometools={mm.GENOMETOOLS_VERSION}"]
        assert mm.MINIMAP2_RELEASE.startswith(mm.MINIMAP2_VERSION)

    def test_the_health_check_names_what_is_missing_and_what_is_wrong(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        status = mm.check_minimap2_health()
        assert not status["ready"] and "not configured" in status["errors"][0]
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        ready = mm.check_minimap2_health()
        assert ready["ready"] and ready["version"] == mm.MINIMAP2_RELEASE and ready["packages"]["genometools"] == mm.GENOMETOOLS_VERSION
        (tmp_path / "minimap2_env" / "bin" / "gt").unlink()
        assert "lacks 'gt'" in mm.check_minimap2_health()["errors"][0]

    def test_the_host_step_adds_minimap2_to_the_preflight_and_the_policy_moved(self) -> None:
        from funsuite_bgc_np.setup_tools import SETUP_STEP_BY_TOOL, required_tools_for_step

        assert required_tools_for_step("gene_prediction", strategy="geneml") == ["geneml", "starfish"]
        assert required_tools_for_step("gene_prediction", strategy="geneml", host_models=True) == ["geneml", "minimap2", "taxdump", "starfish"]  # T587: the host check resolves the species in the pinned taxonomy
        assert required_tools_for_step("gene_prediction", host_models=True) == ["minimap2", "taxdump"]
        combined = required_tools_for_step("gene_prediction", strategy="combined", host_models=True)
        assert combined.count("taxdump") == 1 and combined.count("minimap2") == 1  # the combining strategies list the taxonomy already (the related-species projection)
        assert SETUP_STEP_BY_TOOL["minimap2"].helpers == ("minimap2",)
        assert tuple(int(part) for part in TOOL_DEFAULTS["gene_prediction"]["policy_version"].split(".")) >= (1, 4, 0)  # T564 took 1.4.0 (T563: 1.3.0)
        assert TOOL_DEFAULTS["gene_prediction"]["host_models"]["min_identity"] == 0.99

    def test_the_gate_parameters_are_the_defaults_the_host_models_are_judged_with(self) -> None:
        assert GateParameters.from_defaults().min_intron_nt == 20
        assert HostModelsRecord(source="none", status="no_annotation").status == "no_annotation"


# --------------------------------------------------------------------------------------------------------------------
# The one test that reaches NCBI (integration): `pytest tests/test_host_models_ncbi.py -m network`


@pytest.mark.integration
@pytest.mark.network
def test_a_small_refseq_region_is_fetched_cached_and_parsed(tmp_path: Path) -> None:
    fetcher = NcbiFetcher(cache_dir=tmp_path / "cache")
    report = fetcher.dataset_report(HOST)
    assert report["annotation_info"]["pipeline"] == "NCBI Eukaryotic Annotation Propagation Pipeline"
    region = fetcher.efetch(CONTIG, "gbwithparts", 1998, 9998)
    parsed, window = hm.transcripts_from_genbank(region.path.read_text(), offset=1997)
    assert len(window) == 8001 and parsed.transcripts and not region.fetch.cached
    assert NcbiFetcher(cache_dir=tmp_path / "cache", offline=True).efetch(CONTIG, "gbwithparts", 1998, 9998).fetch.cached


class TestNoSequencedHost:
    """T653 (the user's decision of 2026-11-01): the organism's assemblies found by name, none holding the sequence, mean its host is not sequenced.
    The host step answers that, with a note naming the assemblies, and Gene Prediction stays ``complete``; a host named anywhere that does not place is still a
    failure (the step is ``degraded``)."""

    @staticmethod
    def record(*attempts: tuple[str, str]) -> HostModelsRecord:
        from funsuite_bgc_np.consolidation.models import HostLookupAttempt

        lookup = [HostLookupAttempt(source="option", value=None, outcome="not_given", reason="nothing named")]
        lookup += [HostLookupAttempt(source=source, value=value, outcome="placement_failed", reason="assembly: the input did not place at identity >= 0.99") for source, value in attempts]
        reason = "; ".join(f"{source} {value}: assembly: the input did not place at identity >= 0.99" for source, value in attempts)
        return HostModelsRecord(source="ncbi", status="placement_failed", reason=reason, lookup=lookup)

    def test_assemblies_found_by_name_that_do_not_hold_the_sequence_are_an_answer_with_a_note(self) -> None:
        from funsuite_bgc_np.gene_prediction.host_step import _run_record

        record = self.record(("organism_name", "GCF_000002655.1"), ("organism_name", "GCA_058970245.1"), ("organism_name", "GCA_040126065.1"))
        assert record.no_sequenced_host()
        run = _run_record(record, ["funsuite"], False, [])
        assert run.state == "answered" and run.reasons == [] and run.genes_called == 0
        assert run.note == (
            "no sequenced host holds this sequence: the 3 assemblies of its organism found by name (GCF_000002655.1, GCA_058970245.1, GCA_040126065.1) "
            "did not place it at identity >= 0.99, so the genes were predicted without host-genome models"
        )

    def test_one_assembly_is_said_in_the_singular(self) -> None:
        from funsuite_bgc_np.gene_prediction.host_step import no_sequenced_host_note

        assert "the 1 assembly of its organism found by name (GCF_1.1)" in no_sequenced_host_note(self.record(("organism_name", "GCF_1.1")))

    @pytest.mark.parametrize("named_by", ["dblink", "starbase_comment", "option", "sample_sheet"])
    def test_a_host_named_anywhere_that_does_not_place_is_still_a_failure(self, named_by: str) -> None:
        from funsuite_bgc_np.gene_prediction.host_step import _run_record

        record = self.record((named_by, "GCA_1.1"), ("organism_name", "GCF_2.1"))
        assert not record.no_sequenced_host()
        assert _run_record(record, [], False, []).state == "failed"

    def test_an_explicit_host_option_keeps_the_failure_even_when_only_the_name_found_assemblies(self) -> None:
        from funsuite_bgc_np.gene_prediction.host_step import _run_record

        assert _run_record(self.record(("organism_name", "GCF_2.1")), [], True, []).state == "failed"

    def test_a_host_named_by_the_record_without_annotation_is_answered_with_its_reason(self) -> None:
        """SSB000475.1 of the pilot: the DBLINK names GCA_014805645.1, which NCBI holds without annotation."""
        from funsuite_bgc_np.consolidation.models import HostLookupAttempt
        from funsuite_bgc_np.gene_prediction.host_step import _run_record

        record = HostModelsRecord(
            source="ncbi", status="no_annotation", reason="dblink GCA_014805645.1: NCBI records no annotation for GCA_014805645.1",
            lookup=[HostLookupAttempt(source="dblink", value="GCA_014805645.1", outcome="no_annotation", reason="NCBI records no annotation for GCA_014805645.1")],
        )
        run = _run_record(record, [], False, [])
        assert run.state == "answered" and run.note == (
            "no host-genome models were used (no_annotation: dblink GCA_014805645.1: NCBI records no annotation for GCA_014805645.1), so the genes were predicted without them"
        )
        assert _run_record(record, [], True, []).state == "failed"  # a host the option named that cannot be used is still a failure

    def test_another_status_is_never_read_as_no_sequenced_host(self) -> None:
        for status in ("unavailable", "no_annotation", "no_host"):
            record = self.record(("organism_name", "GCF_2.1")).model_copy(update={"status": status})
            assert not record.no_sequenced_host()


# --------------------------------------------------------------------------------------------------------------------
class TestSameSpeciesAndStrain:
    """T587 (board decision 84, the user's rule of 2026-11-07): Gene Prediction uses a host assembly's gene models only when the assembly is of the same species AND the same strain as the input;
    any other assembly, and one whose species or strain is not shown, is no host assembly found (the run is ``answered``, the step is not degraded). The evidence check against the consensus
    models is unchanged. The species is the NCBI taxon at the species rank of the pinned taxonomy (here the synthetic index plus the taxa of the recorded fixtures), never a name against a name when
    a taxon id exists; the strain goes through ONE normalising function and a culture-collection synonym matches only where a record states it."""

    @staticmethod
    def hints(**fields: Any):
        from funsuite_bgc_np.gene_prediction.host_lookup import HostHints

        return HostHints(**{"organism": "Penicilliopsis zonata", "strain": "CBS 506.65", **fields})

    @staticmethod
    def report(**changes: Any) -> dict[str, Any]:
        report = recorded_report(HOST)
        for key, value in changes.items():
            if key == "taxon":
                report["organism"]["tax_id"] = value
            elif key == "strains":
                report["organism"]["infraspecific_names"] = {"strain": value[0]} if value else {}
                biosample = report["assembly_info"]["biosample"]
                biosample["strain"] = value[0] if value else None
                biosample["attributes"] = [{"name": "strain", "value": v} for v in value]
            elif key == "alias":
                report["assembly_info"]["biosample"]["isolate_name_alias"] = value
        return report

    def verdict(self, hints: Any, report: dict[str, Any]) -> Any:
        from funsuite_bgc_np.gene_prediction.host_identity import check_host_identity

        return check_host_identity(hints, report)

    def test_the_recorded_host_is_of_the_inputs_species_and_strain(self) -> None:
        check = self.verdict(self.hints(), self.report())
        assert check.verdict == "same_species_and_strain" and check.matched_strain == "CBS 506.65"
        # the input records no taxon id, so its organism name names the taxon (T595's exact lookup); the assembly's taxon is a strain of the same species
        assert (check.input_taxon_id, check.input_taxon_source, check.input_species_taxid) == (41063, "name_lookup", 41063)
        assert (check.assembly_taxon_id, check.assembly_species_taxid, check.assembly_organism) == (1073090, 41063, "Penicilliopsis zonata CBS 506.65")
        assert check.assembly_strains == ["CBS 506.65", "CBS:506.65"] and check.input_strain == "CBS 506.65" and check.method == "funsuite-heuristic:host-same-strain"

    def test_a_recorded_taxon_id_decides_the_species_and_a_strain_level_taxon_is_its_species(self) -> None:
        check = self.verdict(self.hints(organism="a name that matches nothing", tax_id="taxon:41063"), self.report())
        assert check.verdict == "same_species_and_strain" and (check.input_taxon_source, check.input_taxon_id) == ("record", 41063)
        strain_level = self.verdict(self.hints(tax_id="taxon:1073090"), self.report(taxon=41063))
        assert strain_level.verdict == "same_species_and_strain"  # a strain-level taxon on one side, its species on the other

    @pytest.mark.parametrize("written", ["cbs 506.65", "CBS506.65", "CBS:506.65", "  CBS   506.65 ", "cbs-506.65"])
    def test_the_strain_is_compared_through_one_normalising_function(self, written: str) -> None:
        assert self.verdict(self.hints(strain=written), self.report()).verdict == "same_species_and_strain"

    def test_a_different_strain_of_the_same_species_is_not_a_host(self) -> None:
        check = self.verdict(self.hints(strain="CBS 999.99"), self.report())
        assert check.verdict == "different_strain" and check.matched_strain is None and check.assembly_strains == ["CBS 506.65", "CBS:506.65"]
        assert "'CBS 999.99'" in check.reason and "'CBS 506.65'" in check.reason  # both strings are in the sentence

    def test_a_culture_collection_synonym_matches_only_where_a_record_states_it(self) -> None:
        report = self.report(strains=["A1163"])
        assert self.verdict(self.hints(strain="CEA10"), report).verdict == "different_strain"
        stated = self.report(strains=["A1163"], alias="CEA10")
        check = self.verdict(self.hints(strain="CEA10"), stated)
        assert check.verdict == "same_species_and_strain" and check.matched_strain == "CEA10"

    def test_another_species_is_not_a_host_whatever_the_strain(self) -> None:
        check = self.verdict(self.hints(organism="Penicillium roqueforti"), self.report())
        assert check.verdict == "different_species" and (check.input_species_taxid, check.assembly_species_taxid) == (5082, 41063)

    @pytest.mark.parametrize(
        ("hints", "report", "side"),
        [
            ({"organism": "A name no taxon has"}, {}, "the input's species is not known"),
            ({"organism": None, "tax_id": None}, {}, "the input's species is not known"),
            ({"tax_id": "taxon:17"}, {}, "has no species in its lineage"),  # a genus
            ({"tax_id": "taxon:41063"}, {"taxon": 987654321}, "the assembly's species is not known"),
        ],
    )
    def test_a_species_the_taxonomy_cannot_show_is_not_the_same_species(self, hints: dict[str, Any], report: dict[str, Any], side: str) -> None:
        check = self.verdict(self.hints(**hints), self.report(**report))
        assert check.verdict == "species_not_assessed" and side in check.reason

    @pytest.mark.parametrize(
        ("strain", "assembly_strains", "missing"),
        [(None, ["CBS 506.65"], ["input"]), ("CBS 506.65", [], ["assembly"]), (None, [], ["input", "assembly"]), ("...", ["CBS 506.65"], ["input"])],
    )
    def test_a_strain_recorded_on_one_side_only_or_on_neither_shows_nothing(self, strain: str | None, assembly_strains: list[str], missing: list[str]) -> None:
        report = self.report(strains=assembly_strains)
        report["assembly_info"]["biosample"].pop("isolate_name_alias", None)
        check = self.verdict(self.hints(strain=strain), report)
        assert check.verdict == "strain_not_recorded" and check.strain_missing_on == missing

    def test_the_contract_refuses_a_verdict_without_what_it_rests_on(self) -> None:
        from funsuite_bgc_np.consolidation.models import HostIdentityCheck, HostLookupAttempt

        with pytest.raises(ValueError, match="names the strain that matched"):
            HostIdentityCheck(verdict="same_species_and_strain", reason="x")
        with pytest.raises(ValueError, match="on which side"):
            HostIdentityCheck(verdict="strain_not_recorded", reason="x")
        assert HostLookupAttempt(source="dblink", value=HOST, outcome="used").identity is None  # a record written before T587 loads

    # ---- the lookup

    def input(self, tmp_path: Path, starship: str, **fields: Any):
        return guard_of(starbase_genbank(tmp_path / "in" / "SSB000003.1.gbk", starship, **{"dblink": HOST, "elements": CONTIG_ONLY_ROW, **fields}))

    def test_the_host_that_is_used_carries_the_check_that_let_it_through(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        result = run(tmp_path, self.input(tmp_path, starship), opener=FakeNcbi())
        used = next(a for a in result.record.lookup if a.outcome == "used")
        assert used.source == "dblink" and used.identity is not None and used.identity.verdict == "same_species_and_strain" and used.identity.matched_strain == "CBS 506.65"

    def test_a_host_of_another_strain_is_no_host_assembly_found_and_is_never_placed(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        argv = stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        opener = FakeNcbi()
        result = run(tmp_path, self.input(tmp_path, starship, strain="CBS 999.99"), opener=opener)
        assert result.record.status == "no_host" and result.candidates == () and result.record.placement is None and result.record.models_intact is None
        dblink = next(a for a in result.record.lookup if a.source == "dblink")
        assert dblink.outcome == "not_same_strain" and dblink.identity is not None and dblink.identity.verdict == "different_strain"
        assert "'CBS 999.99'" in (dblink.reason or "") and "dblink: not used: " in (result.record.reason or "")  # the status reason carries the check's sentence
        # an answer, not a failure: the step stays complete and the genes come from the predictors alone (T653's case)
        assert result.run.state == "answered" and result.run.note.startswith("no host-genome models were used (no_host: ")
        assert not argv.exists()  # minimap2 never ran
        assert not any("efetch" in url for url, _ in opener.requests)  # and no sequence was fetched

    def test_a_strain_recorded_on_one_side_only_is_no_host_assembly_found(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        result = run(tmp_path, self.input(tmp_path, starship, strain=""), opener=FakeNcbi())
        dblink = next(a for a in result.record.lookup if a.source == "dblink")
        assert result.record.status == "no_host" and dblink.outcome == "not_same_strain" and result.run.state == "answered"
        assert dblink.identity is not None and (dblink.identity.verdict, dblink.identity.strain_missing_on, dblink.identity.input_strain) == ("strain_not_recorded", ["input"], None)

    def test_an_explicit_host_of_another_strain_is_final_and_a_failure(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        result = run(tmp_path, self.input(tmp_path, starship, strain="CBS 999.99"), opener=FakeNcbi(), host_assembly=HOST)
        assert [(a.source, a.outcome) for a in result.record.lookup] == [("option", "not_same_strain")]  # the DBLINK is not tried instead of a host the person named
        assert result.record.status == "no_host" and result.run.state == "failed"

    def test_a_rejected_dblink_host_does_not_stop_the_lookup_and_a_rejected_candidate_costs_no_request(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        opener = FakeNcbi()
        guard = self.input(tmp_path, starship, organism="Penicillium flavigenum", strain="OTHER 1")
        result = run(tmp_path, guard, opener=opener)
        sources = [(a.source, a.outcome) for a in result.record.lookup if a.value]
        assert sources == [("dblink", "not_same_strain"), ("starbase_comment", "not_given"), ("organism_name", "not_same_strain")]  # the comment names the same assembly: not fetched again
        by_name = next(a for a in result.record.lookup if a.source == "organism_name")
        assert by_name.value == "GCA_002072365.1" and by_name.identity is not None and by_name.identity.assembly_strains[0] == "IBT 14082"
        assert result.record.status == "no_host" and result.run.state == "answered"
        assert not any("GCA_002072365.1" in url and "dataset_report" in url for url, _ in opener.requests)  # the listing held the report: the rejected candidate was not fetched again

    def test_the_candidate_of_the_inputs_strain_found_by_name_is_not_turned_away(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starship: str) -> None:
        stand_in_programs(tmp_path, monkeypatch, RECORDED_PAF)
        guard = self.input(tmp_path, starship, dblink=None, elements={}, organism="Penicillium flavigenum", strain="IBT 14082")
        result = run(tmp_path, guard, opener=FakeNcbi())
        by_name = next(a for a in result.record.lookup if a.source == "organism_name")
        assert by_name.value == "GCA_002072365.1" and by_name.outcome != "not_same_strain"  # it goes on to be placed (and, with these recordings, to fail there)

    def test_an_assembly_turned_away_is_not_a_named_host_that_failed_to_place(self) -> None:
        from funsuite_bgc_np.consolidation.models import HostLookupAttempt
        from funsuite_bgc_np.gene_prediction.host_step import _run_record, no_sequenced_host_note

        lookup = [
            HostLookupAttempt(source="dblink", value="GCA_1.1", outcome="not_same_strain", reason="not used: another strain"),
            HostLookupAttempt(source="organism_name", value="GCF_2.1", outcome="not_same_strain", reason="not used: another strain"),
            HostLookupAttempt(source="organism_name", value="GCF_3.1", outcome="placement_failed", reason="the input did not place"),
        ]
        record = HostModelsRecord(source="ncbi", status="placement_failed", reason="organism_name GCF_3.1: the input did not place", lookup=lookup)
        assert record.no_sequenced_host()
        assert _run_record(record, [], False, []).state == "answered"
        assert "the 1 assembly of its organism found by name (GCF_3.1)" in no_sequenced_host_note(record)  # only the assembly that was placed and failed
