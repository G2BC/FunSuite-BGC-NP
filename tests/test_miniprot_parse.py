"""The reading of miniprot 0.18's output (T558): the alignments, the positions of the frameshifts and in-frame stops, the classes, the EVM track and the candidate models.

The data are real. ``tests/fixtures/gene_prediction/real/miniprot_af293_locus3k/`` holds six 3 kb windows of *Aspergillus fumigatus* Af293 chromosome 1 (the first 3,000 bp of the
60 kb fragment of ``af293_chr1_frag60k.fasta``, a locus of three exons at 213-2379 on the plus strand) and what the real miniprot 0.18-r281 wrote for each against the 16 proteins
of ``metaeuk_af293_frag60k/targets.faa``: the intact window, a copy with one base deleted at 1300 (a frameshift), a copy with CAA -> TAA at 1906-1908 (an in-frame stop), and the
reverse complement of each (the same biology on the minus strand). ``miniprot_ssb000004_excerpt.gff`` holds five blocks of the real run on Starship SSB000004.1 (the sequence is not committed).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from funsuite_bgc_np.gene_prediction import evidence as ev
from funsuite_bgc_np.gene_prediction import miniprot as mp

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL = REPO_ROOT / "tests" / "fixtures" / "gene_prediction" / "real"
WINDOWS = REAL / "miniprot_af293_locus3k"
EXCERPT = REAL / "miniprot_ssb000004_excerpt.gff"
LIGHT_TABLE = REAL / "metaeuk_af293_frag60k" / "light_set.subset.tsv"
NAMES = ("lesion_intact", "lesion_frameshift", "lesion_stop", "lesion_intact_minus", "lesion_frameshift_minus", "lesion_stop_minus")
STOPS = frozenset({"TAA", "TAG", "TGA"})


def window(name: str) -> tuple[str, str]:
    """``(sequence, miniprot's GFF3)`` of a window."""
    sequence = "".join(line.strip() for line in (WINDOWS / f"{name}.fa").read_text().splitlines() if not line.startswith(">")).upper()
    return sequence, (WINDOWS / f"{name}.gff").read_text()


def alignments_of(name: str) -> list[mp.MiniprotAlignment]:
    return mp.parse_alignments(window(name)[1])


def revcomp(text: str) -> str:
    return text[::-1].translate(str.maketrans("ACGT", "TGCA"))


def by_target(alignments: list[mp.MiniprotAlignment], target: str) -> mp.MiniprotAlignment:
    return next(a for a in alignments if a.target_id == target)


class TestTheAlignments:
    def test_the_intact_window_has_eleven_alignments_of_one_locus_on_the_plus_strand(self):
        alignments = alignments_of("lesion_intact")
        assert len(alignments) == 11 and {a.strand for a in alignments} == {1} and {a.contig for a in alignments} == {"lesion_intact"}
        assert all(a.alignment_id == f"{a.target_id}:{a.rank}" and a.rank == 1 for a in alignments)
        assert all(186 <= a.start and a.end <= 2388 for a in alignments)

    def test_one_alignment_is_read_in_full(self):
        a = by_target(alignments_of("lesion_intact"), "O60177")
        assert (a.start, a.end, a.strand, a.rank) == (213, 2379, 1, 1)
        assert [(e.start, e.end, e.phase, e.query_start, e.query_end) for e in a.exons] == [(213, 869, 0, 389, 615), (1000, 1611, 0, 616, 831), (1783, 2379, 0, 832, 1034)]
        assert (a.identity, a.positive, a.query_length, a.query_start, a.query_end) == (0.3945, 0.5948, 1040, 388, 1034)  # PAF's start is 0-based, the GFF3's Target 1-based: 389
        assert (a.frameshifts, a.stops, a.stop_codon, a.score) == (0, 0, None, 1182)
        assert (a.paf_start, a.paf_end) == (212, 2379) and a.cigar.endswith("M") and a.query_coverage == pytest.approx(646 / 1040)
        assert a.exons[0].score == 497 and a.exons[0].identity == 0.4386

    def test_the_frameshift_attribute_is_read_and_agrees_with_the_paf_tag(self):
        intact = by_target(alignments_of("lesion_intact"), "P79051")
        assert (intact.frameshifts, intact.stops, intact.lesion_flagged) == (1, 0, True)  # a false frameshift of an intact window (a single reference)
        assert sorted(a.frameshifts for a in alignments_of("lesion_frameshift")) == [1] * 9 + [2] * 2  # P79051 and O13762 also have a second, false one

    def test_the_stop_codon_attribute_is_read_and_agrees_with_the_paf_tag(self):
        stops = {a.target_id: a.stops for a in alignments_of("lesion_stop") if a.stops}
        assert stops == {"O13762": 1, "O60177": 1, "P79051": 1, "Q5ACX1": 1, "Q6BIP2": 1, "Q6CJM4": 1}
        assert all(a.lesion_flagged for a in alignments_of("lesion_stop") if a.stops)

    def test_both_lesion_attributes_can_sit_on_one_alignment(self):
        both = by_target(alignments_of("lesion_stop"), "P79051")
        assert (both.frameshifts, both.stops) == (1, 1)

    def test_the_minus_strand_alignments_are_the_mirror_of_the_plus_ones(self):
        plus, minus = alignments_of("lesion_stop"), alignments_of("lesion_stop_minus")
        length = 3000
        for a, b in zip(plus, minus, strict=True):
            assert (a.target_id, b.strand) == (b.target_id, -1)
            assert (b.start, b.end) == (length - a.end + 1, length - a.start + 1)
            assert [(e.start, e.end) for e in b.exons] == sorted((length - e.end + 1, length - e.start + 1) for e in a.exons)
            assert (a.frameshifts, a.stops, a.score) == (b.frameshifts, b.stops, b.score)

    def test_a_real_alignment_that_reaches_the_stop_codon_has_it_in_its_last_exon(self):
        alignments = mp.parse_alignments(EXCERPT.read_text())
        assert [a.target_id for a in alignments] == ["69789_0:0007b7", "69789_0:0007c0", "1070780_0:00122d", "69789_0:0007b9", "986946_0:002f11"]
        plus = alignments[0]
        assert (plus.start, plus.end, plus.stop_codon, plus.start_distance, plus.stop_distance) == (11146, 15576, (15574, 15576), 0, 0)
        assert plus.exons[-1].end == 15576  # miniprot's GFF3 puts the stop codon into the last CDS line
        minus = alignments[1]
        assert (minus.start, minus.end, minus.strand, minus.stop_codon) == (2453, 2887, -1, (2453, 2455))
        assert minus.exons[0].start == 2453

    def test_an_output_with_no_alignment_is_the_header_alone(self):
        assert mp.parse_alignments("##gff-version 3\n") == []


class TestTheTwoDescriptionsMustAgree:
    """The GFF3 and the ##PAF line describe one alignment twice; a difference means the output is not read."""

    TEXT = window("lesion_stop")[1]

    @pytest.mark.parametrize(
        ("old", "new", "message"),
        [
            ("Frameshift=1;Target=P36607", "Frameshift=2;Target=P36607", "Frameshift=2"),
            ("StopCodon=1;Target=O13762", "StopCodon=3;Target=O13762", "StopCodon=3"),
            ("Target=O60177 389 1034", "Target=Q60177 389 1034", "names the protein 'Q60177'"),
            ("\t+\t.\tID=MP000002", "\t-\t.\tID=MP000002", "is on strand -"),
            ("lesion_stop\tminiprot\tmRNA\t213\t2379", "lesion_stop\tminiprot\tmRNA\t214\t2379", "spans 214-2379"),
        ],
    )
    def test_a_difference_is_a_miniprot_error(self, old, new, message):
        assert old in self.TEXT
        with pytest.raises(mp.MiniprotError, match=re.escape(message)):
            mp.parse_alignments(self.TEXT.replace(old, new, 1))

    def test_a_paf_line_without_its_cigar_is_refused(self):
        text = re.sub(r"\tcg:Z:[^\t\n]*", "", self.TEXT, count=1)
        with pytest.raises(mp.MiniprotError, match="has no cg tag"):
            mp.parse_alignments(text)

    def test_a_line_before_any_paf_line_and_an_unknown_feature_are_refused(self):
        with pytest.raises(mp.MiniprotError, match="before any ##PAF line"):
            mp.parse_alignments("##gff-version 3\nx\tminiprot\tmRNA\t1\t9\t1\t+\t.\tID=MP1\n")
        with pytest.raises(mp.MiniprotError, match="'exon' line"):
            mp.parse_alignments(self.TEXT.replace("\tCDS\t", "\texon\t", 1))
        with pytest.raises(mp.MiniprotError, match="9"):
            mp.parse_alignments(self.TEXT + "x\ty\n")

    def test_a_paf_line_with_no_mrna_after_it_is_refused(self):
        paf = next(line for line in self.TEXT.splitlines() if line.startswith("##PAF"))
        with pytest.raises(mp.MiniprotError, match="not followed by an mRNA line"):
            mp.parse_alignments("##gff-version 3\n" + paf + "\n")


class TestTheLog:
    LOG = (WINDOWS / "miniprot_log.txt").read_text()

    def test_the_version_and_the_last_line_are_read(self):
        log = mp.parse_log(self.LOG)
        assert log["version"] == "0.18-r281" == mp.MINIPROT_VERSION
        assert (log["real_time_s"], log["cpu_time_s"], log["peak_rss_gb"]) == (0.066, 0.062, 0.067)

    def test_a_log_without_a_version_is_refused(self):
        with pytest.raises(mp.MiniprotError, match="Version"):
            mp.parse_log("[M::main] Real time: 1 sec; CPU: 1 sec; Peak RSS: 0.1 GB\n")

    def test_a_log_without_its_last_line_still_gives_the_version(self):
        assert mp.parse_log("[M::main] Version: 0.18-r281\n") == {"version": "0.18-r281"}


class TestWhereTheLesionsAre:
    """The CIGAR is walked along the sequence; the count of each kind must equal miniprot's own, on every alignment of every window, on both strands."""

    @pytest.mark.parametrize("name", NAMES)
    def test_every_alignment_of_the_window_is_walked_and_its_counts_agree_with_miniprot(self, name):
        sequence, text = window(name)
        total_fs = total_st = 0
        for a in mp.parse_alignments(text):
            sites = mp.alignment_sites(a, sequence)  # raises when the counts differ
            assert sum(site.signal == mp.SIGNAL_FRAMESHIFT for site in sites) == a.frameshifts
            assert sum(site.signal == mp.SIGNAL_STOP for site in sites) == a.stops
            if not a.lesion_flagged:
                assert sites == []
            total_fs += a.frameshifts
            total_st += a.stops
        assert (total_fs, total_st) == {"lesion_stop": (3, 6), "lesion_frameshift": (13, 0), "lesion_intact": (1, 0)}[name.removesuffix("_minus")]

    @pytest.mark.parametrize("name", ["lesion_stop", "lesion_stop_minus"])
    def test_a_stop_site_is_the_stop_codon_and_it_is_where_the_base_was_changed(self, name):
        sequence, text = window(name)
        strand = -1 if name.endswith("minus") else 1
        found = []
        for a in mp.parse_alignments(text):
            for site in mp.alignment_sites(a, sequence):
                if site.signal == mp.SIGNAL_STOP:
                    codon = sequence[site.start - 1 : site.end]
                    assert (codon if strand == 1 else revcomp(codon)) in STOPS and site.end - site.start == 2
                    found.append((site.start, site.end))
        # CAA -> TAA at 1906-1908 of the plus window; the same bases of the reverse complement
        assert found == ([(1906, 1908)] * 6 if strand == 1 else [(1093, 1095)] * 6)  # 3000 - 1908 + 1 = 1093

    @pytest.mark.parametrize("name", ["lesion_frameshift", "lesion_frameshift_minus"])
    def test_the_frameshifts_of_the_deleted_base_lie_near_it_on_either_strand(self, name):
        sequence, text = window(name)
        strand = -1 if name.endswith("minus") else 1
        deleted = 1300 if strand == 1 else len(sequence) - 1300 + 1  # the base was deleted at 1300 of the plus window; the minus window is 2,999 bp
        sites = [site for a in mp.parse_alignments(text) for site in mp.alignment_sites(a, sequence) if site.signal == mp.SIGNAL_FRAMESHIFT]
        assert len(sites) == 13  # eleven alignments, two of them with two frameshifts (one is the false one of the intact window, at 873 or 2127)
        near = [site for site in sites if abs(site.start - deleted) <= 30]
        assert len(near) == 11

    def test_the_minus_sites_are_the_plus_sites_mirrored(self):
        plus_sequence, plus_text = window("lesion_stop")
        minus_sequence, minus_text = window("lesion_stop_minus")
        plus = sorted((s.start, s.end, s.signal) for a in mp.parse_alignments(plus_text) for s in mp.alignment_sites(a, plus_sequence))
        minus = sorted((s.start, s.end, s.signal) for a in mp.parse_alignments(minus_text) for s in mp.alignment_sites(a, minus_sequence))
        mirrored = sorted((3000 - end + 1, 3000 - start + 1, signal) for start, end, signal in plus)
        assert minus == mirrored

    def test_a_sequence_that_is_not_the_one_miniprot_read_is_refused(self):
        sequence, text = window("lesion_stop")
        a = by_target(mp.parse_alignments(text), "O60177")
        changed = sequence[:1905] + "CAA" + sequence[1908:]  # the stop codon back to a sense codon: miniprot counted one stop, the walk finds none
        with pytest.raises(mp.MiniprotError, match="holds 0 frameshift\\(s\\) and 0 in-frame stop\\(s\\), but miniprot counts 0 and 1"):
            mp.alignment_sites(a, changed)
        with pytest.raises(mp.MiniprotError, match="outside the sequence"):
            mp.alignment_sites(a, sequence[:2000])

    def test_a_cigar_the_walk_does_not_read_is_refused(self):
        sequence, text = window("lesion_stop")
        a = by_target(mp.parse_alignments(text), "O60177")
        from dataclasses import replace

        with pytest.raises(mp.MiniprotError, match="holds an operation"):
            mp.alignment_sites(replace(a, cigar=a.cigar + "5X"), sequence)
        with pytest.raises(mp.MiniprotError, match="consumes"):
            mp.alignment_sites(replace(a, cigar="10M"), sequence)

    def test_the_genetic_code_decides_what_a_stop_is(self):
        sequence, text = window("lesion_stop")
        a = by_target(mp.parse_alignments(text), "O60177")
        with pytest.raises(mp.MiniprotError, match="but miniprot counts"):
            mp.alignment_sites(a, sequence, frozenset({"TAG", "TGA"}))  # TAA is not a stop in this code, so the walk finds none


class TestTheClasses:
    def test_a_clean_alignment_is_intact_at_the_coverage_and_partial_below_it(self):
        a = by_target(alignments_of("lesion_intact"), "O60177")
        assert (a.query_coverage, a.lesion_flagged) == (pytest.approx(0.6212, abs=1e-4), False)
        assert mp.classify(a, False, min_coverage=0.6) == mp.CLASS_INTACT
        assert mp.classify(a, False, min_coverage=0.8) == mp.CLASS_PARTIAL
        assert mp.classify(a, False, min_coverage=0.6212) == mp.CLASS_PARTIAL  # the coverage is "at least": 646/1040 is just under 0.6212

    def test_a_flagged_alignment_is_called_or_unconfirmed_whatever_its_coverage(self):
        a = by_target(alignments_of("lesion_stop"), "O13762")
        assert a.lesion_flagged
        assert mp.classify(a, True, min_coverage=0.0) == mp.CLASS_LESION_CALLED
        assert mp.classify(a, False, min_coverage=0.0) == mp.CLASS_LESION_UNCONFIRMED


class TestTheTrack:
    @staticmethod
    def converter_rows(text: str, keep: set[str]) -> list[tuple]:
        """What ``EvmUtils/misc/miniprot_GFF_2_EVM_alignment_GFF3.py`` of EVidenceModeler 2.1.0 makes of the CDS lines of the alignments in ``keep`` (read at the tag): the evidence
        type, the feature, the score as the exon's identity in percent, the strand and the phase unchanged, and the protein coordinates of the exon in ``Target``."""
        rows = []
        for line in text.splitlines():
            columns = line.split("\t")
            if len(columns) == 9 and columns[2] == "CDS":
                attributes = dict(piece.split("=", 1) for piece in columns[8].split(";"))
                target = attributes["Target"].split(" ")[0]
                if target in keep:
                    identity = float(attributes["Identity"])
                    rows.append((columns[0], int(columns[3]), int(columns[4]), "{0:.2f}".format(identity * 100), columns[6], columns[7], attributes["Target"]))
        return rows

    @pytest.mark.parametrize("name", ["lesion_intact", "lesion_stop_minus"])
    def test_the_track_is_what_the_evm_converter_makes_of_the_intact_alignments(self, name):
        sequence, text = window(name)
        alignments = mp.parse_alignments(text)
        classes = {a.alignment_id: mp.classify(a, a.lesion_flagged, min_coverage=0.5) for a in alignments}
        track = mp.evm_track_text(alignments, classes)
        lines = track.splitlines()
        assert lines[0] == "##gff-version 3"
        intact = {a.target_id for a in alignments if classes[a.alignment_id] == mp.CLASS_INTACT}
        assert len(intact) == {"lesion_intact": 10, "lesion_stop_minus": 3}[name]  # the window's one false frameshift (P79051) and the 8 alignments of the stop copy are not intact
        rows = [line.split("\t") for line in lines[1:]]
        assert all(row[1] == "miniprot_protAln" == mp.EVM_PROTEIN_SOURCE and row[2] == ev.EVM_PROTEIN_FEATURE for row in rows)
        mine = sorted((row[0], int(row[3]), int(row[4]), row[5], row[6], row[7], re.search(r"Target=(.+)$", row[8]).group(1)) for row in rows)
        assert mine == sorted(self.converter_rows(text, intact))
        ids = {re.search(r"ID=([^;]+)", row[8]).group(1) for row in rows}
        assert ids == {f"{target}:1" for target in intact}
        assert not any("lesion" in row[8] for row in rows)

    def test_a_flagged_alignment_is_in_no_track(self):
        alignments = alignments_of("lesion_frameshift")
        classes = {a.alignment_id: mp.CLASS_LESION_CALLED for a in alignments}
        assert mp.evm_track_text(alignments, classes) == "##gff-version 3\n"

    def test_the_track_does_not_depend_on_the_order_of_the_alignments(self):
        alignments = alignments_of("lesion_intact")
        classes = {a.alignment_id: mp.CLASS_INTACT for a in alignments}
        assert mp.evm_track_text(alignments, classes) == mp.evm_track_text(alignments[::-1], classes)


class TestTheCandidateModels:
    def test_a_complete_intact_alignment_is_a_candidate_with_the_stop_codon_in_its_cds(self):
        alignments = mp.parse_alignments(EXCERPT.read_text())
        plus = alignments[0]
        assert [(s.start, s.end, s.phase) for s in mp.complete_model_segments(plus)] == [
            (11146, 11241, 0), (11293, 11331, 0), (11545, 11755, 0), (11813, 11954, 2), (12018, 13013, 1), (13077, 15576, 1)
        ]
        minus = alignments[1]  # the stop codon is at the low end, inside the first exon of the ascending list
        assert [(s.start, s.end, s.phase) for s in mp.complete_model_segments(minus)] == [(2453, 2768, 1), (2817, 2887, 0)]

    def test_an_alignment_that_stops_short_of_the_protein_or_is_flagged_is_no_candidate(self):
        alignments = mp.parse_alignments(EXCERPT.read_text())
        reads_through = alignments[3]  # 69789_0:0007b9: a whole protein with a stop codon, and an in-frame stop inside it
        assert (reads_through.stops, reads_through.stop_codon) == (1, (7169, 7171)) and mp.complete_model_segments(reads_through) is not None  # a complete structure ...
        short = alignments[4]  # 986946_0:002f11: ends 204 nt before a stop, starts 51 nt after a methionine
        assert (short.stop_codon, short.start_distance, short.stop_distance, short.frameshifts) == (None, 51, 204, 1)
        assert mp.complete_model_segments(short) is None
        partial = by_target(alignments_of("lesion_intact"), "O60177")
        assert partial.stop_codon is None and mp.complete_model_segments(partial) is None

    def test_one_candidate_per_distinct_structure_with_its_references_counted(self):
        alignments = mp.parse_alignments(EXCERPT.read_text())
        origins = {
            "69789_0:0007b7": mp.ProteinOrigin("69789_0:0007b7", "orthodb", "69789", "69789_0"),
            "69789_0:0007c0": mp.ProteinOrigin("69789_0:0007c0", "orthodb", "69789", "69789_0"),
            "1070780_0:00122d": mp.ProteinOrigin("1070780_0:00122d", "orthodb", "1070780", "1070780_0"),
            "69789_0:0007b9": mp.ProteinOrigin("69789_0:0007b9", "orthodb", "69789", "69789_0"),
            "986946_0:002f11": mp.ProteinOrigin("986946_0:002f11", "orthodb", "986946", "986946_0"),
        }
        classes = {a.alignment_id: mp.classify(a, a.lesion_flagged, min_coverage=0.8) for a in alignments}
        assert list(classes.values()) == [mp.CLASS_INTACT] * 3 + [mp.CLASS_LESION_CALLED] * 2
        candidates, complete = mp.candidate_models(alignments, classes, origins, method=mp.miniprot_method())
        # the flagged alignment that is a complete structure (69789_0:0007b9) is no candidate: only an intact alignment is one; the two minus-strand ones differ in their structures
        assert complete == 3 and len(candidates) == 3
        assert [(c.start, c.end, c.strand) for c in candidates] == [(2453, 2887, -1), (2453, 3158, -1), (11146, 15576, 1)]
        best = candidates[2]
        assert (best.tool, best.candidate_id, best.method, best.score) == ("miniprot", "69789_0:0007b7:1", "upstream:miniprot@0.18-r281", 6495.0)
        assert best.attributes["references"] == "1" and best.attributes["organisms"] == "1" and best.attributes["target"] == "69789_0:0007b7"
        assert best.cds_length == 3984 == 3 * 1327 + 3  # the protein's codons and the stop codon
        # two references with the same structure are one candidate that counts both
        twin = mp.MiniprotAlignment(**{**alignments[0].__dict__, "alignment_id": "X:1", "target_id": "X", "score": alignments[0].score - 1})
        origins["X"] = mp.ProteinOrigin("X", "light_set", "5", "")
        classes["X:1"] = mp.CLASS_INTACT
        merged, _ = mp.candidate_models([*alignments, twin], classes, origins, method=mp.miniprot_method())
        assert len(merged) == 3 and merged[2].candidate_id == "69789_0:0007b7:1" and merged[2].attributes["references"] == "2" and merged[2].attributes["organisms"] == "2"
