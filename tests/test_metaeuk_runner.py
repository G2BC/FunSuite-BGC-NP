"""Gene Prediction: MetaEuk's search of the protein evidence, the pre-selection of OrthoDB proteins for miniprot and the EVM track
(T563, ``docs/gene_prediction.md`` section 4.5).

The unit tier runs FunSuite's side of the contract against a stand-in ``metaeuk`` command whose every output is a **real output of MetaEuk 7.bba0d80**
(``tests/fixtures/gene_prediction/real/metaeuk_*``, ``tests/metaeuk_testkit.py``): the six commands and their options, the environment, the time limit, the reading
of MetaEuk's own options table, the cross-checks between its outputs, the tables, the EVM track, the failures and the three paths (the command, the Snakemake
adapter and the strategy registry). The integration tier at the end runs the real MetaEuk in its helper environment (``FUNSUITE_METAEUK_ENV``) on the
60 kb fragment of *Aspergillus fumigatus* Af293 chromosome 1 against a small database made of the proteins it hits, at 1 and 4 threads.
"""

from __future__ import annotations

import inspect
import json
import os
import re
import shutil
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np import cli
from funsuite_bgc_np.cli import build_parser, main
from funsuite_bgc_np.consolidation.models import GenePredictorRun
from funsuite_bgc_np.defaults import TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.gene_prediction import METAEUK_TOOLS, STRATEGY_TOOLS, candidates as candidates_module, evidence as ev, metaeuk as mk, runner as runner_module, strategies
from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input
from funsuite_bgc_np.gene_prediction.runner import fasta_text
from funsuite_bgc_np.gene_prediction.strategies import PREDICTOR_RUNNERS
from funsuite_bgc_np.reporting import TimeLimit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_runner_testkit import policy_at_least  # noqa: E402
from metaeuk_testkit import fake_metaeuk_environment, read_calls, write_scenario  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "gene_prediction"
REAL = FIXTURES / "real"
FRAGMENT = REAL / "af293_chr1_frag60k.fasta"  # 60,000 bp of A. fumigatus Af293 chromosome 1, record Af293_chr1_200001_260000
LIGHT = REAL / "metaeuk_af293_frag60k"  # the real outputs of a search of that fragment against the light set (16 calls, 2 predictions)
FULL = REAL / "metaeuk_af293_frag100k_full_database"  # the real predictions of a 100 kb fragment against the whole database (34 predictions)
STARSHIP = REAL / "metaeuk_ssb000004_full_database"  # `funsuite metaeuk` on Starship SSB000004.1 (19,953 bp) against the whole database: 974 calls, 9 predictions
OVERLAP1 = REAL / "metaeuk_ssb000004_overlap1"  # the same search with `reduceredundancy --overlap 1` (T578): only the files that differ from STARSHIP (10 predictions)
SUPPRESSED = "69789_0:0007b7|SSB000004.1|+|11145"  # the 6-exon representative (2580 bits) that reduceredundancy left out of the predictions
RIVAL = "2972119_0:002091|SSB000004.1|+|9835"  # the 4-exon prediction (1890 bits) that overlaps it; both have a combined E-value of 0
CONTIG = "Af293_chr1_200001_260000"
MODULE_ORDER = ["createdb", "predictexons", "reduceredundancy", "unitesetstofasta", "unitesetstofasta", "groupstoacc"]


def limit(minutes: float = 30) -> TimeLimit:
    return TimeLimit.start("metaeuk", minutes, tool="MetaEuk test")


def read_light_lookup() -> dict[int, tuple[str, int]]:
    return dataset_lookup(LIGHT)


def dataset_hits(directory: Path, **kwargs) -> ev.MetaeukHits:
    return ev.assemble_hits(
        ev.read_headers_map(directory / "calls.headersMap.tsv"),
        ev.read_headers_map(directory / "predictions.headersMap.tsv"),
        ev.read_groups(directory / "groups.tsv"),
        ev.read_cds_rows(directory / "predictions.gff"),
        **kwargs,
    )


def light_hits() -> ev.MetaeukHits:
    return dataset_hits(LIGHT)


def starship_hits() -> ev.MetaeukHits:
    return dataset_hits(STARSHIP)


def overlap1_hits() -> ev.MetaeukHits:
    """The Starship's four outputs of the run with ``--overlap 1``: the calls and the groups are those of the run without it (byte-identical), the predictions differ."""
    return ev.assemble_hits(
        ev.read_headers_map(STARSHIP / "calls.headersMap.tsv"),
        ev.read_headers_map(OVERLAP1 / "predictions.headersMap.tsv"),
        ev.read_groups(STARSHIP / "groups.tsv"),
        ev.read_cds_rows(OVERLAP1 / "predictions.gff"),
        allow_overlaps=True,
    )


def dataset_lookup(directory: Path) -> dict[int, tuple[str, int]]:
    path = directory / "targetDB.lookup.subset"
    return ev.read_lookup(path, {int(line.split("\t")[0]) for line in path.read_text().splitlines()})


def full_database_predictions() -> list[ev.MapLine]:
    return ev.read_headers_map(FULL / "predictions.headersMap.tsv")


def gff_cds_lines(path: Path) -> list[list[str]]:
    return [line.split("\t") for line in path.read_text().splitlines() if line and not line.startswith("#") and line.split("\t")[2] == "CDS"]


# --------------------------------------------------------------------------------------------------------------------
# The header and MetaEuk's other outputs


class TestTheHeader:
    PLUS = "340414_0:00240f|af293_frag_1.0-1.1Mb|+|942|4.217e-274|6|76798|78740|76798[76798]:76980[76980]:183[183]|77025[77043]:77408[77408]:384[366]|77480[77480]:78118[78118]:639[639]|78181[78184]:78372[78372]:192[189]|78472[78478]:78636[78636]:165[159]|78684[78684]:78740[78740]:57[57]"
    MINUS = "1287682_0:001284|af293_frag_1.0-1.1Mb|-|89|2.533e-17|2|66140|66312|66312[66312]:66232[66232]:81[81]|66202[66202]:66140[66140]:63[63]"

    def test_a_plus_strand_call_is_one_based_with_the_codons_it_takes(self):
        call = ev.parse_header(">" + self.PLUS)
        assert (call.target_id, call.contig, call.strand, call.bitscore, call.evalue) == ("340414_0:00240f", "af293_frag_1.0-1.1Mb", "+", 942, "4.217e-274")
        assert (call.low_coord, call.start, call.end, len(call.exons)) == (76798, 76799, 78741, 6)
        assert call.key == "340414_0:00240f|af293_frag_1.0-1.1Mb|+|76798"
        first, second = call.exons[0], call.exons[1]
        assert (first.start, first.end, first.cds_start, first.cds_end) == (76799, 76981, 76799, 76981)
        # the second exon is 77025..77408 (0-based) but takes only 366 of its 384 nucleotides: from 77043 (0-based)
        assert (second.start, second.end, second.cds_start, second.cds_end) == (77026, 77409, 77044, 77409)
        assert second.cds_end - second.cds_start + 1 == 366

    def test_a_minus_strand_call_lists_its_exons_in_transcript_order_and_ascending_coordinates(self):
        call = ev.parse_header(self.MINUS)
        assert (call.strand, call.low_coord, call.start, call.end) == ("-", 66140, 66141, 66313)
        assert [(e.start, e.end) for e in call.exons] == [(66233, 66313), (66141, 66203)]  # the transcript starts at the highest coordinate
        assert call.key == "1287682_0:001284|af293_frag_1.0-1.1Mb|-|66140"

    def test_a_minus_strand_exon_that_gives_up_codons_keeps_the_narrower_interval(self):
        header = "protein_acc|contig_acc|-|1146|0|2|3|1875|1875[1875]:970[970]:906[906]|893[869]:3[3]:891[867]"  # the README's own example
        call = ev.parse_header(header)
        assert (call.exons[1].start, call.exons[1].end, call.exons[1].cds_start, call.exons[1].cds_end) == (4, 894, 4, 870)
        assert call.evalue == "0" and call.evalue_number == 0.0

    @pytest.mark.parametrize(
        ("header", "message"),
        [
            ("not a header", "not a MetaEuk header"),
            ("T|c|+|10|1e-5|2|0|99|0[0]:99[99]:100[100]", "declares 2 exons"),
            ("T|c|+|10|1e-5|1|0|99|0[0]:98[98]:99[99]", "not the span of its exons"),
            ("T|c|+|10|1e-5|1|0|99|0[0]:99[99]:90[90]", "inconsistent"),
            ("T|c|+|10|1e-5|1|0|99|[0]0[0]:99[99]:100[100]", "is not 'low[taken]:high[taken]:length[taken]'"),
            ("T|c|+|10|1e-5|1|99|0|99[99]:0[0]:100[100]", "low_coord 99 above high_coord 0"),
            ("T|c|+|10|1e-5|1|0|99|0[0]:99[99]:100[100]|extra", "declares 1 exons"),
        ],
    )
    def test_a_header_other_than_the_documented_form_is_refused(self, header, message):
        with pytest.raises(ev.EvidenceError, match=re.escape(message)):
            ev.parse_header(header)

    def test_every_real_prediction_of_the_whole_database_run_agrees_with_the_gff_it_was_written_with(self):
        """34 predictions on both strands and with overlap-shortened exons: the header and MetaEuk's GFF (1-based, CDS at the taken codons) say the same."""
        lines = full_database_predictions()
        assert len(lines) == 34 and {line.call.strand for line in lines} == {"+", "-"}
        assert any(e.cds_start != e.start or e.cds_end != e.end for line in lines for e in line.call.exons)  # shortened exons occur
        scored = ev.attach_cds_scores([line.call for line in lines], ev.read_cds_rows(FULL / "predictions.gff"))
        assert sum(len(call.exons) for call in scored) == len(gff_cds_lines(FULL / "predictions.gff"))
        assert all(e.score is not None and e.score > 0 for call in scored for e in call.exons)

    def test_a_gff_that_disagrees_with_the_header_by_one_base_is_refused(self, tmp_path):
        lines = full_database_predictions()
        gff = (FULL / "predictions.gff").read_text().splitlines()
        edited = False
        for index, line in enumerate(gff):
            fields = line.split("\t")
            if not edited and len(fields) == 9 and fields[2] == "CDS":
                fields[4] = str(int(fields[4]) + 1)
                gff[index] = "\t".join(fields)
                edited = True
        path = tmp_path / "predictions.gff"
        path.write_text("\n".join(gff) + "\n")
        with pytest.raises(ev.EvidenceError, match="disagree"):
            ev.attach_cds_scores([line.call for line in lines], ev.read_cds_rows(path))

    def test_a_gff_with_a_missing_or_an_extra_prediction_is_refused(self, tmp_path):
        calls = [line.call for line in full_database_predictions()]
        rows = ev.read_cds_rows(FULL / "predictions.gff")
        missing = dict(rows)
        missing.pop(calls[0].key)
        with pytest.raises(ev.EvidenceError, match="no CDS line"):
            ev.attach_cds_scores(calls, missing)
        with pytest.raises(ev.EvidenceError, match="not predictions"):
            ev.attach_cds_scores(calls[1:], rows)

    def test_the_headers_map_and_groups_files_have_the_documented_shape(self, tmp_path):
        bad = tmp_path / "bad.tsv"
        bad.write_text("a\tb\tc\n")
        with pytest.raises(ev.EvidenceError, match="6 tab-separated fields"):
            ev.read_headers_map(bad)
        with pytest.raises(ev.EvidenceError, match="2 tab-separated fields"):
            ev.read_groups(bad)


class TestTheHits:
    def test_the_real_outputs_account_for_each_other(self):
        hits = light_hits()
        assert (len(hits.calls), len(hits.predictions)) == (16, 2)
        assert sorted(hits.groups) == sorted(call.key for call in hits.predictions)
        group_of = hits.group_of
        assert len(group_of) == 16 and set(group_of.values()) == set(hits.groups)
        # the biggest group is the O60177 locus (three Schizosaccharomyces pombe and S. cerevisiae-like homologues share its exons)
        rep = f"O60177|{CONTIG}|+|212"
        assert rep in hits.groups and len(hits.groups[rep]) > 5 and rep in hits.groups[rep]
        assert all(hits.target_keys[call.key] > 0 for call in hits.calls)

    def test_the_predictions_have_the_exon_scores_of_the_gff(self):
        hits = light_hits()
        first = next(call for call in hits.predictions if call.target_id == "O60177")
        assert [(e.cds_start, e.cds_end, e.score) for e in first.exons] == [(213, 851, 203), (997, 2379, 247)]

    @pytest.mark.parametrize("mutation", ["call_in_no_group", "call_twice", "unknown_grouped_key", "foreign_representative", "prediction_changed", "duplicate_call"])
    def test_outputs_that_do_not_account_for_each_other_are_refused(self, mutation):
        calls = ev.read_headers_map(LIGHT / "calls.headersMap.tsv")
        predictions = ev.read_headers_map(LIGHT / "predictions.headersMap.tsv")
        groups = {rep: list(members) for rep, members in ev.read_groups(LIGHT / "groups.tsv").items()}
        rows = ev.read_cds_rows(LIGHT / "predictions.gff")
        some_rep = next(iter(groups))
        if mutation == "call_in_no_group":
            groups[some_rep].remove(next(key for key in groups[some_rep] if key != some_rep))
        elif mutation == "call_twice":
            other = [rep for rep in groups if rep != some_rep][0]
            groups[other].append(next(key for key in groups[some_rep] if key != some_rep))
        elif mutation == "unknown_grouped_key":
            groups[some_rep].append("ZZZ|c|+|1")
        elif mutation == "foreign_representative":
            groups["ZZZ|c|+|1"] = ["ZZZ|c|+|1"]
        elif mutation == "prediction_changed":
            changed = predictions[0].call
            predictions[0] = ev.MapLine(predictions[0].target_key, ev.MetaeukCall(**{**changed.__dict__, "bitscore": changed.bitscore + 1}))
        elif mutation == "duplicate_call":
            calls.append(calls[0])
        with pytest.raises(ev.EvidenceError):
            ev.assemble_hits(calls, predictions, groups, rows)

    def test_a_representative_must_be_in_its_own_group(self):
        calls = ev.read_headers_map(LIGHT / "calls.headersMap.tsv")
        predictions = ev.read_headers_map(LIGHT / "predictions.headersMap.tsv")
        groups = {rep: list(members) for rep, members in ev.read_groups(LIGHT / "groups.tsv").items()}
        rep = next(iter(groups))
        other = [r for r in groups if r != rep][0]
        groups[other].append(rep)
        groups[rep].remove(rep)
        with pytest.raises(ev.EvidenceError):
            ev.assemble_hits(calls, predictions, groups, ev.read_cds_rows(LIGHT / "predictions.gff"))


# --------------------------------------------------------------------------------------------------------------------
# Where a target came from, the tables, the pre-selection


class TestTheSourceOfAHit:
    def test_the_lookup_tells_the_light_set_from_orthodb(self, tmp_path):
        hits = light_hits()
        lookup = read_light_lookup()
        assert set(ev.resolve_sources(hits, lookup).values()) == {"light_set"}
        # the same keys told to come from the second input FASTA are OrthoDB's
        moved = {key: (fasta_id, ev.LOOKUP_FILE_ORTHODB) for key, (fasta_id, _) in lookup.items()}
        assert set(ev.resolve_sources(hits, moved).values()) == {"orthodb"}

    def test_a_lookup_that_names_another_protein_or_another_file_is_refused(self):
        hits = light_hits()
        lookup = read_light_lookup()
        key = next(iter(lookup))
        with pytest.raises(ev.EvidenceError, match="in the database's lookup but"):
            ev.resolve_sources(hits, {**lookup, key: ("SOMEONE_ELSE", 0)})
        with pytest.raises(ev.EvidenceError, match="neither the light set nor OrthoDB"):
            ev.resolve_sources(hits, {**lookup, key: (lookup[key][0], 2)})

    def test_a_key_the_lookup_does_not_hold_is_refused(self):
        with pytest.raises(ev.EvidenceError, match="are not in targetDB.lookup.subset"):
            ev.read_lookup(LIGHT / "targetDB.lookup.subset", {5718, 123456789})

    def test_the_organism_of_an_orthodb_protein_is_the_part_before_the_colon(self):
        assert ev.orthodb_organism("330879_0:000157") == "330879_0"


class TestThePreselection:
    @pytest.fixture
    def orthodb_hits(self):
        """The 34 real predictions of the whole-database run as calls of their own groups, all told to come from OrthoDB (their ids are OrthoDB's)."""
        lines = full_database_predictions()
        scored = ev.attach_cds_scores([line.call for line in lines], ev.read_cds_rows(FULL / "predictions.gff"))
        hits = ev.MetaeukHits(calls=tuple(scored), predictions=tuple(scored), groups={call.key: (call.key,) for call in scored}, target_keys={call.key: i for i, call in enumerate(scored)})
        sources = {call.target_id: "orthodb" for call in scored}
        return hits, sources

    def test_it_lists_the_orthodb_proteins_with_a_call_best_first(self, orthodb_hits):
        hits, sources = orthodb_hits
        rows = ev.preselect(hits, sources)
        assert [row.target_id for row in rows] == sorted({call.target_id for call in hits.calls}, key=lambda t: (-max(c.bitscore for c in hits.calls if c.target_id == t), t))
        assert all(row.is_prediction and row.calls >= 1 for row in rows)
        assert [row.best_bitscore for row in rows] == sorted((row.best_bitscore for row in rows), reverse=True)
        assert rows[0].organism_id == rows[0].target_id.split(":")[0]

    def test_the_light_set_is_not_listed_because_it_is_aligned_in_full(self, orthodb_hits):
        hits, _ = orthodb_hits
        half = sorted({call.target_id for call in hits.calls})[::2]
        sources = {call.target_id: ("light_set" if call.target_id in half else "orthodb") for call in hits.calls}
        listed = {row.target_id for row in ev.preselect(hits, sources)}
        assert listed.isdisjoint(half) and listed == {call.target_id for call in hits.calls} - set(half)

    def test_nothing_is_cut_and_a_protein_with_several_calls_is_one_row(self, orthodb_hits):
        hits, sources = orthodb_hits
        first = hits.calls[0]
        second_locus = ev.MetaeukCall(**{**first.__dict__, "contig": "other", "low_coord": first.low_coord + 1_000_000})
        doubled = ev.MetaeukHits(
            calls=(*hits.calls, second_locus),
            predictions=hits.predictions,
            groups={**hits.groups, second_locus.key: (second_locus.key,)},
            target_keys={**hits.target_keys, second_locus.key: 999},
        )
        rows = {row.target_id: row for row in ev.preselect(doubled, sources)}
        assert len(rows) == len({call.target_id for call in hits.calls})
        assert rows[first.target_id].calls == 1 + sum(1 for call in hits.calls if call.target_id == first.target_id)

    def test_no_score_threshold_or_count_limit_of_funsuite_applies(self):
        source = inspect.getsource(ev.preselect)
        assert "TOOL_DEFAULTS" not in source and "[:" not in source

    def test_the_file_is_a_tsv_with_the_documented_columns_and_the_ids_read_back(self, orthodb_hits, tmp_path):
        hits, sources = orthodb_hits
        path = tmp_path / "metaeuk_preselection.tsv"
        path.write_text(ev.format_preselection(ev.preselect(hits, sources)))
        assert path.read_text().splitlines()[0].split("\t") == list(ev.PRESELECTION_COLUMNS)
        assert ev.read_preselection_ids(path) == [row.target_id for row in ev.preselect(hits, sources)]
        path.write_text("a\tb\n")
        with pytest.raises(ev.EvidenceError, match="does not have the columns"):
            ev.read_preselection_ids(path)

    def test_a_search_that_found_nothing_has_the_header_alone(self):
        empty = ev.MetaeukHits(calls=(), predictions=(), groups={}, target_keys={})
        assert ev.preselect(empty, {}) == [] and ev.format_preselection([]).splitlines() == ["\t".join(ev.PRESELECTION_COLUMNS)]


# --------------------------------------------------------------------------------------------------------------------
# The EVM track


class TestTheEvmTrack:
    def test_the_rows_are_the_cds_lines_of_metaeuks_gff_in_evms_spliced_alignment_format(self):
        hits = light_hits()
        track = ev.format_evm_track(hits.predictions).splitlines()
        assert track[0] == "##gff-version 3"
        expected = []
        for fields in gff_cds_lines(LIGHT / "predictions.gff"):
            key = fields[8].split("TCS_ID=")[1].split(";")[0].rsplit("_CDS_", 1)[0]
            expected.append(
                (fields[0], ev.EVM_PROTEIN_SOURCE, "nucleotide_to_protein_match", fields[3], fields[4], fields[5], fields[6], ".", f"ID={key};Target={fields[8].split('Target_ID=')[1].split(';')[0]}")
            )
        assert sorted(tuple(row.split("\t")) for row in track[1:]) == sorted(expected)

    def test_the_committed_track_is_what_the_code_writes(self):
        assert (LIGHT / "metaeuk_protein_alignments.gff3").read_text() == ev.format_evm_track(light_hits().predictions)

    def test_evm_reads_it_as_one_chain_per_prediction(self):
        """The regular expressions of ``parse_evidence_chains`` in EVidenceModeler 2.1.0's ``evidence_modeler.pl`` (read at the tag)."""
        lines = full_database_predictions()
        scored = ev.attach_cds_scores([line.call for line in lines], ev.read_cds_rows(FULL / "predictions.gff"))
        chains: dict[str, list[tuple[int, int, str]]] = {}
        for row in ev.format_evm_track(scored).splitlines()[1:]:
            fields = row.split("\t")
            assert len(fields) == 9 and fields[1] == ev.EVM_PROTEIN_SOURCE and fields[2] == "nucleotide_to_protein_match" and fields[7] == "."
            chain_id = re.search(r"ID=([^; ]+)", fields[8]).group(1)  # evm: $attributes =~ /ID=([^; ]+)/
            target = re.search(r"(Target|Query)=([^; ]+)", fields[8]).group(2)
            assert "Parent=" not in fields[8] and int(fields[3]) <= int(fields[4]) and fields[6] in "+-"
            chains.setdefault(chain_id, []).append((int(fields[3]), int(fields[4]), target))
        assert len(chains) == len(scored) == 34
        for call in scored:
            segments = chains[call.key]
            assert [(a, b) for a, b, _ in segments] == sorted((e.cds_start, e.cds_end) for e in call.exons)  # ascending, at the codons taken
            assert {t for _, _, t in segments} == {call.target_id}

    def test_target_has_the_accession_alone_because_metaeuk_reports_no_target_coordinates(self):
        row = ev.format_evm_track(light_hits().predictions).splitlines()[1].split("\t")[8]
        assert re.fullmatch(r"ID=[^;]+;Target=[^;\s]+", row)

    def test_the_score_is_the_bit_score_of_the_exon_unchanged(self):
        hits = light_hits()
        scores = [row.split("\t")[5] for row in ev.format_evm_track(hits.predictions).splitlines()[1:]]
        assert sorted(scores) == sorted(fields[5] for fields in gff_cds_lines(LIGHT / "predictions.gff"))

    def test_chains_are_ordered_by_position_and_the_file_does_not_depend_on_the_order_metaeuk_wrote(self):
        calls = list(light_hits().predictions)
        assert ev.format_evm_track(calls) == ev.format_evm_track(list(reversed(calls)))

    def test_a_prediction_without_exon_scores_cannot_be_written(self):
        unscored = [line.call for line in full_database_predictions()]
        with pytest.raises(ev.EvidenceError, match="without a bit score"):
            ev.format_evm_track(unscored)

    def test_a_search_with_no_prediction_is_the_header_alone(self):
        assert ev.format_evm_track([]) == "##gff-version 3\n"

    def test_a_contig_name_cannot_break_an_attribute(self):
        assert ev.attribute_value("a;b=c,d e|f:g") == "a%3Bb%3Dc%2Cd%20e|f:g"

    def test_the_evidence_type_is_the_name_the_weights_file_uses(self):
        assert ev.EVM_PROTEIN_SOURCE == "metaeuk_protAln"


# --------------------------------------------------------------------------------------------------------------------
# What a run may ask of MetaEuk


class TestTheOptions:
    @pytest.mark.parametrize("value", [1, 2, 14, 0, -5, True, "15", 15.0])
    def test_a_minimal_intron_below_the_floor_or_not_an_integer_is_refused(self, value):
        with pytest.raises(mk.MetaeukError, match="--min-intron .* is refused: the smallest value allowed is 15"):
            mk.check_min_intron(value)

    @pytest.mark.parametrize("value", [None, 15, 16, 100])
    def test_none_the_floor_and_above_pass(self, value):
        assert mk.check_min_intron(value) == value

    def test_min_intron_1_is_impossible(self):
        with pytest.raises(mk.MetaeukError, match="--min-intron 1 is refused"):
            mk.predictexons_options(4, min_intron=1)

    def test_the_floor_is_metaeuks_own_default_and_lives_in_the_defaults(self):
        assert TOOL_DEFAULTS["gene_prediction"]["metaeuk_min_intron_floor"] == 15 == mk.min_intron_floor()
        table = (LIGHT / "predictexons_options_table.txt").read_text()
        assert mk.parse_effective_options(table)["min_intron"] == "15"  # what 7.bba0d80 printed for a run at its defaults

    def test_the_default_options_are_the_threads_and_the_memory_limit_alone(self):
        assert mk.predictexons_options(4) == ["--threads", "4", "--split-memory-limit", "5G"]
        assert TOOL_DEFAULTS["gene_prediction"]["metaeuk_split_memory_limit"] == "5G"
        assert mk.predictexons_options(2, split_memory_limit="3G", min_intron=20) == ["--threads", "2", "--split-memory-limit", "3G", "--min-intron", "20"]
        with pytest.raises(mk.MetaeukError):
            mk.predictexons_options(0)

    def test_overlap_1_is_given_to_reduceredundancy_only_when_the_policy_or_the_caller_allows_it(self, tmp_path, monkeypatch):
        prefix = fake_metaeuk_environment(tmp_path)
        monkeypatch.setenv("FUNSUITE_METAEUK_ENV", str(prefix))
        args = (tmp_path / "in.fa", tmp_path / "work", tmp_path / "raw", tmp_path / "db", mk.predictexons_options(2))
        # the command builder's own default is MetaEuk's (--overlap 0); the policy (T578, the user's decision of 2026-10-30) is on
        assert "--overlap" not in mk.search_commands(*args)["reduceredundancy"] and "--overlap" not in mk.search_commands(*args, allow_overlaps=False)["reduceredundancy"]
        assert mk.search_commands(*args, allow_overlaps=True)["reduceredundancy"][-4:-2] == ["--overlap", "1"]
        assert TOOL_DEFAULTS["gene_prediction"]["metaeuk_allow_same_strand_overlaps"] is True and mk.same_strand_overlaps_allowed() is True
        assert policy_at_least(1, 6, 0)  # T578 moved the policy version to 1.6.0 (1.5.0 is T555-T557's); a later card moves it again, so this reads it as "at least"
        monkeypatch.setitem(TOOL_DEFAULTS["gene_prediction"], "metaeuk_allow_same_strand_overlaps", False)
        assert mk.same_strand_overlaps_allowed() is False

    def test_the_six_commands(self, tmp_path, monkeypatch):
        prefix = fake_metaeuk_environment(tmp_path)
        monkeypatch.setenv("FUNSUITE_METAEUK_ENV", str(prefix))
        commands = mk.search_commands(tmp_path / "in.fa", tmp_path / "work", tmp_path / "raw", tmp_path / "db" / "targetDB", mk.predictexons_options(3))
        assert list(commands) == list(mk.MODULES)
        binary = str(prefix / "bin" / "metaeuk")
        assert [command[:2] for command in commands.values()] == [[binary, name.split("_")[0]] for name in commands]
        assert commands["createdb"][-4:] == ["--dbtype", "2", "-v", "2"]
        assert commands["predictexons"][-4:] == ["--threads", "3", "--split-memory-limit", "5G"] or commands["predictexons"][-4:] == mk.predictexons_options(3)
        assert all("--min-intron" not in command for command in commands.values())
        assert commands["predictexons"][3] == str(tmp_path / "db" / "targetDB") and commands["unitesetstofasta_predictions"][-3] == str(tmp_path / "raw" / "predictions")

    def test_source_never_passes_the_option_with_a_value_below_the_floor(self):
        """T558 asks that ``--min-intron 1`` appear nowhere: the only way to give the option is :func:`predictexons_options`, which checks it."""
        directory = REPO_ROOT / "src" / "funsuite_bgc_np" / "gene_prediction"
        for path in directory.glob("*.py"):
            for number, line in enumerate(path.read_text().splitlines(), start=1):
                code = line.split("#", 1)[0]
                assert not re.search(r"""["']--min-intron["']\s*,\s*["']\d""", code), f"{path.name}:{number}"


class TestTheOptionsTable:
    TABLE = (LIGHT / "predictexons_options_table.txt").read_text()

    def test_the_options_a_run_used_are_read_from_the_table_metaeuk_prints(self):
        effective = mk.parse_effective_options("some banner\n\n" + self.TABLE + "\nextractorfs ...\n")
        assert effective["version"] == "7.bba0d80"
        assert effective["min_intron"] == "15" and effective["max_intron"] == "10000" and effective["min_exon_aa"] == "11"
        assert effective["metaeuk_eval"] == "0.001" and effective["metaeuk_tcov"] == "0.5" and effective["max_exon_sets"] == "1"
        assert effective["evalue"] == "100" and effective["sensitivity"] == "4" and effective["max_seqs"] == "300"
        assert effective["split_memory_limit"] == "5G" and effective["threads"] == "2"

    def test_a_table_without_the_intron_or_the_version_is_refused(self):
        without_intron = "\n".join(line for line in self.TABLE.splitlines() if not line.startswith("Minimal intron length"))
        with pytest.raises(mk.MetaeukError, match="no 'Minimal intron length'"):
            mk.parse_effective_options(without_intron)
        with pytest.raises(mk.MetaeukError, match="no options table"):
            mk.parse_effective_options("nothing here\n")

    def test_the_number_of_splits_is_the_largest_step_count(self):
        text = "Process prefiltering step 1 of 21\nstuff\nProcess prefiltering step 21 of 21\n"
        assert mk.prefilter_splits(text) == 21 and mk.prefilter_splits("no splits") == 1


# --------------------------------------------------------------------------------------------------------------------
# The runner against the stand-in


@pytest.fixture
def guard(tmp_path):
    return check_single_sequence_input(FRAGMENT, 1_192_580)


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """A fake helper environment whose modules write the real outputs of the light-set run, the evidence pre-flight standing in for an installed database, and
    a scenario writer."""
    prefix = fake_metaeuk_environment(tmp_path)
    monkeypatch.setenv("FUNSUITE_METAEUK_ENV", str(prefix))
    database = tmp_path / "database" / "targetDB"
    database.parent.mkdir()
    shutil.copyfile(LIGHT / "targetDB.lookup.subset", database.with_name("targetDB.lookup"))
    light_table = {"path": LIGHT / "light_set.subset.tsv"}
    monkeypatch.setattr(mk, "metaeuk_database_prefix", lambda root=None: database)
    monkeypatch.setattr(mk, "light_table_path", lambda root=None: light_table["path"])
    monkeypatch.setattr(mk, "evidence_problems", lambda root=None, deep=False: [])
    monkeypatch.setattr(mk, "check_database_order", lambda: None)
    monkeypatch.setattr(mk, "database_provenance", lambda: {"prefix": "metaeuk/targetDB", "inputs": ["light_set.faa", "v13.0/Pezizomycotina_odb13.fa"], "metaeuk_version": "7.bba0d80"})
    calls = tmp_path / "calls.jsonl"
    scenario_file = tmp_path / "scenario.json"
    monkeypatch.setenv("FAKE_METAEUK_SCENARIO", str(scenario_file))

    class Fake:
        env = prefix
        call_log = calls

        @staticmethod
        def scenario(dataset: Path = LIGHT, **overrides):
            """The scenario of the real outputs in ``dataset`` (the light-set run or the Starship's run against the whole database); the database's
            lookup and the light-set table the run reads are those of the dataset."""
            shutil.copyfile(dataset / "targetDB.lookup.subset", database.with_name("targetDB.lookup"))
            light_table["path"] = dataset / "light_set.subset.tsv"
            progress = dataset / "prefilter_progress.txt"
            scenario = {
                "calls": str(calls),
                "options_table": str(LIGHT / "predictexons_options_table.txt"),
                "files": {
                    "predictions.headersMap.tsv": str(dataset / "predictions.headersMap.tsv"),
                    "predictions.gff": str(dataset / "predictions.gff"),
                    "calls.headersMap.tsv": str(dataset / "calls.headersMap.tsv"),
                    "groups.tsv": str(dataset / "groups.tsv"),
                },
                "search_log": progress.read_text() if progress.is_file() else "Process prefiltering step 1 of 1\n",
            }
            scenario.update(overrides)
            return write_scenario(scenario_file, **scenario)

        @staticmethod
        def calls_made():
            return read_calls(calls)

    return Fake


class TestTheRunner:
    def test_a_search_leaves_the_layout_and_an_answered_record(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        result = mk.run_metaeuk_search(guard, out, cpus=3, limit=limit())
        assert result.answered, result.reason
        run = result.run
        assert (run.tool, run.label, run.role, run.state, run.required) == ("metaeuk", "MetaEuk", "protein_evidence", "answered", True)
        assert (run.method, run.version, run.commit) == ("upstream:metaeuk@7.bba0d80", "7.bba0d80", mk.METAEUK_COMMIT)
        assert run.genes_called is None and run.raw_dir == "raw/metaeuk" and run.wall_time_s is not None
        assert run.argv[1] == "predictexons" and run.argv[-4:] == ["--threads", "3", "--split-memory-limit", "5G"]
        assert (out / "input" / f"{CONTIG}.fa").read_text() == fasta_text(guard.record_id, guard.sequence)
        for relative in (
            "raw/metaeuk/console.txt", "raw/metaeuk/predictions.fas", "raw/metaeuk/predictions.codon.fas", "raw/metaeuk/predictions.headersMap.tsv",
            "raw/metaeuk/predictions.gff", "raw/metaeuk/calls.headersMap.tsv", "raw/metaeuk/groups.tsv",
            "evidence/metaeuk_hits.tsv", "evidence/metaeuk_preselection.tsv", "evidence/metaeuk_protein_alignments.gff3", "evidence/metaeuk.run.json",
        ):
            assert (out / relative).is_file(), relative
        assert not (out / "raw" / "metaeuk" / "work").exists()  # MetaEuk's working databases and tmp are removed
        assert not list((out / "raw" / "metaeuk").glob("calls.fas")) and not list((out / "raw" / "metaeuk").glob("calls.gff"))
        assert set(result.files) >= {"hits_tsv", "preselection_tsv", "evm_track_gff3", "run_json", "raw_groups", "console"}

    def test_the_tables_and_the_track_are_the_committed_ones(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        result = mk.run_metaeuk_search(guard, out, cpus=2, limit=limit())
        assert result.answered
        assert (out / "evidence" / "metaeuk_hits.tsv").read_text() == (LIGHT / "metaeuk_hits.tsv").read_text()
        assert (out / "evidence" / "metaeuk_protein_alignments.gff3").read_text() == (LIGHT / "metaeuk_protein_alignments.gff3").read_text()
        assert (out / "evidence" / "metaeuk_preselection.tsv").read_text() == (LIGHT / "metaeuk_preselection.tsv").read_text()
        rows = (out / "evidence" / "metaeuk_hits.tsv").read_text().splitlines()
        header = rows[0].split("\t")
        assert header == list(ev.HITS_COLUMNS) and len(rows) == 17
        assert sum(row.split("\t")[header.index("is_prediction")] == "yes" for row in rows[1:]) == 2  # two predictions
        assert all(row.split("\t")[header.index("group_written")] == "yes" for row in rows[1:])  # none suppressed here

    def test_the_run_record_has_the_counts_the_options_the_database_and_the_memory(self, tmp_path, fake, guard):
        fake.scenario()
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=4, limit=limit())
        p = result.run.parameters
        assert (p["calls"], p["predictions"], p["calls_light_set"], p["calls_orthodb"], p["targets_light_set"], p["targets_orthodb"]) == (16, 2, 16, 0, 16, 0)
        assert p["calls_by_set"] == {"swissprot_fungi": 16} and p["preselected_orthodb_proteins"] == 0 and p["light_set_aligned_in_full"] is True
        assert p["threads"] == 4 and p["split_memory_limit"] == "5G" and p["prefilter_splits"] == 1
        assert p["effective_options"]["min_intron"] == "15" and p["effective_options"]["version"] == "7.bba0d80"
        assert p["min_intron_floor"] == 15 and p["input_length_bp"] == 60000 and p["contig"] == CONTIG
        assert p["database"]["metaeuk_version"] == "7.bba0d80" and p["evm_source"] == "metaeuk_protAln"
        assert list(p["commands"]) == list(mk.MODULES) and set(p["module_wall_time_s"]) == set(mk.MODULES)
        assert p["peak_rss_limit_bytes"] == 16 * 1024**3 and "peak_rss_bytes" in p
        saved = json.loads((tmp_path / "out" / "evidence" / "metaeuk.run.json").read_text())
        assert GenePredictorRun.model_validate(saved["run"]) == result.run and (saved["calls"], saved["predictions"]) == (16, 2)

    def test_the_modules_run_in_order_with_the_environment_threads_and_no_other_option(self, tmp_path, fake, guard):
        fake.scenario()
        mk.run_metaeuk_search(guard, tmp_path / "out", cpus=3, limit=limit())
        calls = fake.calls_made()
        assert [call["argv"][0] for call in calls] == MODULE_ORDER
        predictexons = calls[1]["argv"]
        assert predictexons[-4:] == ["--threads", "3", "--split-memory-limit", "5G"] and len(predictexons) == 9
        assert all("--min-intron" not in call["argv"] for call in calls)
        assert calls[0]["argv"][-4:] == ["--dbtype", "2", "-v", "2"] and Path(calls[0]["argv"][1]).name == f"{CONTIG}.fa"
        assert Path(calls[0]["cwd"]).name == "metaeuk" and Path(calls[0]["cwd"]).parent.name == "raw"
        for call in calls:
            assert call["env"]["PATH"].startswith(str(fake.env / "bin")) and "PYTHONPATH" not in call["env"] and "PYTHONHOME" not in call["env"]
            assert call["env"]["OMP_NUM_THREADS"] == "3"
        assert calls[3]["argv"][3].endswith("preds") and calls[4]["argv"][3].endswith("calls")

    def test_the_console_keeps_every_modules_command_and_output(self, tmp_path, fake, guard):
        fake.scenario(console="done\n")
        mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit())
        console = (tmp_path / "out" / "raw" / "metaeuk" / CONSOLE).read_text()
        assert all(f"[{name}]" in console for name in mk.MODULES) and "MMseqs Version:" in console and console.count("done") == 6

    def test_the_search_leaves_no_candidate_and_no_metaeuk_model_is_a_gene(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        result = mk.run_metaeuk_search(guard, out, cpus=2, limit=limit())
        assert result.answered
        assert not (out / "candidates").exists()  # a predictor's candidates are written there; MetaEuk's models are evidence
        assert result.run.genes_called is None and result.run.role == "protein_evidence"
        assert "metaeuk" not in PREDICTOR_RUNNERS and "metaeuk" not in strategies.runnable_strategies()
        for module in (candidates_module, runner_module):  # `strategies` names MetaEuk since T559: it runs the search as a stage of `combined`, as evidence only
            assert "metaeuk" not in inspect.getsource(module).lower().replace("metaeuk is not", ""), module.__name__
        assert not any(path.suffix in (".gbk", ".gb") for path in out.rglob("*"))  # no GenBank: Gene Prediction keeps no gene from this search

    def test_a_rerun_holds_only_its_own_files(self, tmp_path, fake, guard):
        fake.scenario()
        out = tmp_path / "out"
        mk.run_metaeuk_search(guard, out, cpus=2, limit=limit())
        (out / "evidence" / "metaeuk_stale.tsv").write_text("old\n")
        (out / "raw" / "metaeuk" / "stale.txt").write_text("old\n")
        assert mk.run_metaeuk_search(guard, out, cpus=2, limit=limit()).answered
        assert not (out / "evidence" / "metaeuk_stale.tsv").exists() and not (out / "raw" / "metaeuk" / "stale.txt").exists()

    def test_the_order_in_which_metaeuk_wrote_its_lines_does_not_change_the_tables(self, tmp_path, fake, guard):
        reversed_calls = tmp_path / "calls.reversed.tsv"
        reversed_calls.write_text("".join(reversed((LIGHT / "calls.headersMap.tsv").read_text().splitlines(keepends=True))))
        fake.scenario()
        a = mk.run_metaeuk_search(guard, tmp_path / "a", cpus=2, limit=limit())
        scenario = json.loads(Path(os.environ["FAKE_METAEUK_SCENARIO"]).read_text())
        scenario["files"]["calls.headersMap.tsv"] = str(reversed_calls)
        write_scenario(Path(os.environ["FAKE_METAEUK_SCENARIO"]), **scenario)
        b = mk.run_metaeuk_search(guard, tmp_path / "b", cpus=2, limit=limit())
        assert a.answered and b.answered
        for name in ("metaeuk_hits.tsv", "metaeuk_preselection.tsv", "metaeuk_protein_alignments.gff3"):
            assert (tmp_path / "a" / "evidence" / name).read_bytes() == (tmp_path / "b" / "evidence" / name).read_bytes()

    def test_a_search_that_found_nothing_is_an_answer(self, tmp_path, fake, guard):
        empty = tmp_path / "empty.tsv"
        empty.write_text("")
        fake.scenario(files={"predictions.headersMap.tsv": str(empty), "predictions.gff": str(empty), "calls.headersMap.tsv": str(empty), "groups.tsv": str(empty)})
        out = tmp_path / "out"
        result = mk.run_metaeuk_search(guard, out, cpus=2, limit=limit())
        assert result.answered and result.run.parameters["calls"] == 0 and result.run.parameters["preselected_orthodb_proteins"] == 0
        assert (out / "evidence" / "metaeuk_protein_alignments.gff3").read_text() == "##gff-version 3\n"
        assert (out / "evidence" / "metaeuk_preselection.tsv").read_text().splitlines() == ["\t".join(ev.PRESELECTION_COLUMNS)]

    def test_a_requested_minimal_intron_at_or_above_the_floor_is_passed_and_checked_against_the_table(self, tmp_path, fake, guard):
        fake.scenario(table_replace=[["Minimal intron length                                       \t15", "Minimal intron length                                       \t20"]])
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit(), min_intron=20)
        assert result.answered, result.reason
        assert fake.calls_made()[1]["argv"][-2:] == ["--min-intron", "20"] and result.run.parameters["effective_options"]["min_intron"] == "20"

    def test_a_minimal_intron_below_the_floor_is_raised_before_anything_runs(self, tmp_path, fake, guard):
        fake.scenario()
        with pytest.raises(mk.MetaeukError, match="--min-intron 1 is refused"):
            mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit(), min_intron=1)
        assert fake.calls_made() == [] and not (tmp_path / "out").exists()

    def test_a_table_that_shows_a_minimal_intron_below_the_floor_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(table_replace=[["Minimal intron length                                       \t15", "Minimal intron length                                       \t1"]])
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit())
        assert not result.answered and "minimal intron length of 1, below the floor 15" in result.reason
        assert not (tmp_path / "out" / "evidence" / "metaeuk_hits.tsv").exists()

    def test_a_table_that_shows_the_default_when_another_value_was_asked_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario()
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit(), min_intron=40)
        assert not result.answered and "not the 40 asked for" in result.reason

    def test_another_version_than_the_pin_fails_the_run(self, tmp_path, fake, guard):
        fake.scenario(table_replace=[["\t7.bba0d80", "\t7.deadbee"]])
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit())
        assert not result.answered and "7.deadbee ran, but 7.bba0d80 is pinned" in result.reason

    @pytest.mark.parametrize("module", ["createdb", "predictexons", "reduceredundancy", "unitesetstofasta", "groupstoacc"])
    def test_a_module_that_fails_fails_the_run_with_its_last_lines_and_leaves_no_table(self, tmp_path, fake, guard, module):
        fake.scenario(exit={module: 7}, stderr={module: "MetaEuk exploded in " + module + "\n"})
        out = tmp_path / "out"
        result = mk.run_metaeuk_search(guard, out, cpus=2, limit=limit())
        assert not result.answered and result.run.state == "failed" and result.run.role == "protein_evidence"
        assert "exited with status 7" in result.reason and f"MetaEuk exploded in {module}" in result.reason
        assert not (out / "raw" / "metaeuk" / "work").exists() and not list((out / "evidence").glob("metaeuk*.tsv"))
        label = {"unitesetstofasta": "unitesetstofasta_predictions"}.get(module, module)  # the first of the two runs of that command fails
        assert f"[{label}]" in (out / "raw" / "metaeuk" / CONSOLE).read_text()  # the failed module's output is kept
        assert result.hits is None and result.preselected == ()

    def test_a_run_past_its_time_limit_fails_naming_the_limit(self, tmp_path, fake, guard):
        fake.scenario(sleep={"predictexons": 30})
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=TimeLimit.start("metaeuk", 0.02, tool="MetaEuk test"))
        assert not result.answered and "time limit" in result.reason and "timeouts.metaeuk" in result.reason

    def test_a_missing_environment_is_a_failed_run_naming_the_setup_command(self, tmp_path, guard, monkeypatch):
        monkeypatch.delenv("FUNSUITE_METAEUK_ENV", raising=False)
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit())
        assert not result.answered and "funsuite setup --tools metaeuk" in result.reason

    def test_an_evidence_database_that_is_not_installed_is_a_failed_run(self, tmp_path, fake, guard, monkeypatch):
        fake.scenario()
        monkeypatch.setattr(mk, "evidence_problems", lambda root=None, deep=False: ["The light set and the MetaEuk database are not installed. Run 'funsuite setup --tools gene_evidence'."])
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit())
        assert not result.answered and "protein evidence is not usable" in result.reason and "gene_evidence" in result.reason
        assert fake.calls_made() == []

    def test_a_record_id_that_metaeuks_headers_cannot_carry_is_refused(self, tmp_path, fake):
        fake.scenario()
        source = tmp_path / "piped.fa"
        source.write_text(">a|b\n" + "ACGT" * 100 + "\n")
        result = mk.run_metaeuk_search(check_single_sequence_input(source, 1000), tmp_path / "out", cpus=2, limit=limit())
        assert not result.answered and "a '|' or a space" in result.reason and fake.calls_made() == []

    def test_a_gff_that_disagrees_with_the_headers_fails_the_run(self, tmp_path, fake, guard):
        edited = tmp_path / "edited.gff"
        edited.write_text((LIGHT / "predictions.gff").read_text().replace("\tCDS\t213\t851\t", "\tCDS\t213\t850\t"))
        fake.scenario(files={
            "predictions.headersMap.tsv": str(LIGHT / "predictions.headersMap.tsv"), "predictions.gff": str(edited),
            "calls.headersMap.tsv": str(LIGHT / "calls.headersMap.tsv"), "groups.tsv": str(LIGHT / "groups.tsv"),
        })
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit())
        assert not result.answered and "disagree" in result.reason

    def test_a_peak_above_the_steps_memory_fails_the_run_and_says_so(self, tmp_path, fake, guard, monkeypatch):
        fake.scenario()
        readings = iter([1_000, 20 * 1024**3])
        monkeypatch.setattr(mk, "children_peak_rss_bytes", lambda: next(readings))
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit())
        assert not result.answered and "20.0 GB, is above the step's 16 GB" in result.reason and "The evidence was not lowered to fit" in result.reason

    def test_a_peak_that_is_not_above_an_earlier_child_is_recorded_as_unknown(self, tmp_path, fake, guard, monkeypatch):
        fake.scenario()
        monkeypatch.setattr(mk, "children_peak_rss_bytes", lambda: 5_000)
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit())
        assert result.answered and result.run.parameters["peak_rss_bytes"] is None and "not above" in result.run.parameters["peak_rss_note"]

    def test_the_database_order_check_and_the_provenance_read_the_manifest(self, monkeypatch):
        manifest = {
            "policy_version": "1.1.0",
            "light_set": {"fasta": {"sha256": "a" * 64}, "records": 42385},
            "orthodb_partition": {"release": "v13.0", "md5": "b" * 32, "records": 16547483, "organism_list_sha256": "c" * 64},
            "metaeuk_database": {
                "prefix": "metaeuk/targetDB", "metaeuk_version": "7.bba0d80", "argv": ["metaeuk", "createdb"], "build_seconds": 31.5, "bytes": 9,
                "inputs": ["light_set.faa", "v13.0/Pezizomycotina_odb13.fa"],
                "files": {"targetDB": {"sha256": "d" * 64}, "targetDB.lookup": {"sha256": "e" * 64}},
            },
        }
        monkeypatch.setattr(mk, "read_evidence_manifest", lambda root=None: manifest)
        mk.check_database_order()
        provenance = mk.database_provenance()
        assert provenance["target_db_sha256"] == "d" * 64 and provenance["partition_md5"] == "b" * 32 and provenance["light_set_records"] == 42385
        manifest["metaeuk_database"]["inputs"] = ["v13.0/Pezizomycotina_odb13.fa", "light_set.faa"]
        with pytest.raises(mk.MetaeukError, match="in that order"):
            mk.check_database_order()
        monkeypatch.setattr(mk, "read_evidence_manifest", lambda root=None: None)
        with pytest.raises(mk.MetaeukError, match="does not record the MetaEuk database"):
            mk.database_provenance()


CONSOLE = "console.txt"


class TestAStarshipAgainstTheWholeDatabase:
    """The real outputs of ``funsuite metaeuk`` on Starship SSB000004.1 (Penicillium roqueforti, 19,953 bp) against the light set and the OrthoDB partition,
    **with ``reduceredundancy`` at MetaEuk's default (``--overlap 0``, the policy of T563 and the option ``metaeuk_allow_same_strand_overlaps`` off)**:
    974 calls in 10 groups, of which MetaEuk wrote 9 predictions. The group of the 10th (the best-scoring: 6 exons, 2580 bits, 633 calls) overlaps a 4-exon prediction
    (1890 bits) and is left out by ``reduceredundancy``'s default rule because both combined E-values are 0 and the tie goes to the lower start. Since T578 the policy
    asks for ``--overlap 1``; these tests set the option off to read this output, and :class:`TestTheSameStarshipWithOverlap1` has the output of the policy."""

    def test_the_outputs_account_for_each_other_with_one_suppressed_representative(self):
        hits = starship_hits()
        assert (len(hits.calls), len(hits.predictions), len(hits.groups)) == (974, 9, 10)
        assert [call.key for call in hits.suppressed] == [SUPPRESSED] and hits.suppressed_by == {SUPPRESSED: RIVAL}
        suppressed = hits.suppressed[0]
        rival = next(call for call in hits.predictions if call.key == RIVAL)
        assert (suppressed.bitscore, suppressed.evalue, len(suppressed.exons)) == (2580, "0", 6)
        assert (rival.bitscore, rival.evalue, len(rival.exons)) == (1890, "0", 4)
        assert rival.low_coord < suppressed.low_coord  # the tie of E-values is broken by the lower start: the better bit score loses
        assert sorted((len(group) for group in hits.groups.values()), reverse=True) == [633, 199, 60, 35, 27, 15, 2, 1, 1, 1]
        assert len(hits.groups[SUPPRESSED]) == 633 and SUPPRESSED not in {call.key for call in hits.predictions}

    def test_overlap_1_would_have_written_all_ten_so_a_run_that_asked_for_it_cannot_miss_one(self):
        with pytest.raises(ev.EvidenceError, match=r"--overlap 1 was given but 1 representative\(s\) are not among MetaEuk's predictions"):
            dataset_hits(STARSHIP, allow_overlaps=True)

    def test_a_missing_representative_is_accepted_only_for_the_overlap_rule(self):
        calls = ev.read_headers_map(STARSHIP / "calls.headersMap.tsv")
        predictions = ev.read_headers_map(STARSHIP / "predictions.headersMap.tsv")
        groups = ev.read_groups(STARSHIP / "groups.tsv")
        rows = ev.read_cds_rows(STARSHIP / "predictions.gff")
        without_rival = [line for line in predictions if line.call.key != RIVAL]
        rows_without_rival = {key: value for key, value in rows.items() if key != RIVAL}
        with pytest.raises(ev.EvidenceError, match="no written prediction on the same strand overlaps it"):
            ev.assemble_hits(calls, without_rival, groups, rows_without_rival)
        # a rival with a worse combined E-value than the suppressed representative could not have suppressed it
        worse = [ev.MapLine(line.target_key, ev.MetaeukCall(**{**line.call.__dict__, "evalue": "1e-5"})) if line.call.key == RIVAL else line for line in predictions]
        calls_worse = [ev.MapLine(line.target_key, worse[[p.call.key for p in predictions].index(RIVAL)].call) if line.call.key == RIVAL else line for line in calls]
        with pytest.raises(ev.EvidenceError, match="no written prediction on the same strand overlaps it"):
            ev.assemble_hits(calls_worse, worse, groups, rows)

    def test_every_target_comes_from_the_set_the_lookup_says_and_the_light_set_is_a_few_aspergilli(self):
        hits = starship_hits()
        sources = ev.resolve_sources(hits, dataset_lookup(STARSHIP))
        by_source = {name: sorted(t for t, source in sources.items() if source == name) for name in ("light_set", "orthodb")}
        assert (len(by_source["light_set"]), len(by_source["orthodb"])) == (8, 966)
        assert all(re.fullmatch(r"\d+_\d+:[0-9a-f]+", target) for target in by_source["orthodb"])
        assert by_source["light_set"] == sorted(["Q4WA22", "A1C9M6", "A1D9Z6", "Q2UNX5", "Q0UL22", "A2QX45", "Q1DW80", "A2R345"])
        assert all(hits.group_of[call.key] == SUPPRESSED for call in hits.calls if sources[call.target_id] == "light_set")  # all eight lie in the suppressed group

    def test_the_preselection_is_the_966_orthodb_proteins_and_none_of_the_light_set(self):
        hits = starship_hits()
        sources = ev.resolve_sources(hits, dataset_lookup(STARSHIP))
        rows = ev.preselect(hits, sources)
        assert len(rows) == 966 == len({call.target_id for call in hits.calls if sources[call.target_id] == "orthodb"})
        assert all(sources[row.target_id] == "orthodb" for row in rows) and sum(row.calls for row in rows) == 966
        assert rows[0].best_bitscore == max(call.bitscore for call in hits.calls if sources[call.target_id] == "orthodb") == 2580
        assert sum(row.is_prediction for row in rows) == 9  # the nine predictions are all OrthoDB proteins
        assert ev.format_preselection(rows) == (STARSHIP / "metaeuk_preselection.tsv").read_text()
        assert ev.read_preselection_ids(STARSHIP / "metaeuk_preselection.tsv") == [row.target_id for row in rows]

    def test_the_track_has_the_nine_written_chains_and_not_the_suppressed_one(self):
        track = ev.format_evm_track(starship_hits().predictions)
        assert track == (STARSHIP / "metaeuk_protein_alignments.gff3").read_text()
        chains = {re.search(r"ID=([^;]+)", line).group(1) for line in track.splitlines()[1:]}
        assert len(chains) == 9 and RIVAL in chains and SUPPRESSED not in chains
        assert len(track.splitlines()) - 1 == len(gff_cds_lines(STARSHIP / "predictions.gff"))

    def test_the_hits_table_says_which_calls_belong_to_a_group_with_no_prediction(self):
        hits = starship_hits()
        sources = ev.resolve_sources(hits, dataset_lookup(STARSHIP))
        wanted = {target for target, source in sources.items() if source == "light_set"}
        rows = ev.hit_rows(hits, sources, mk.read_light_set_rows(STARSHIP / "light_set.subset.tsv", wanted))
        assert ev.format_table(ev.HITS_COLUMNS, rows) == (STARSHIP / "metaeuk_hits.tsv").read_text()
        assert sum(row["group_written"] == "no" for row in rows) == 633 and sum(row["is_prediction"] == "yes" for row in rows) == 9
        assert {row["set"] for row in rows} == {"orthodb", "swissprot_fungi"}

    def test_the_runner_reads_it_and_records_the_suppressed_representative(self, tmp_path, fake, guard):
        fake.scenario(STARSHIP)
        out = tmp_path / "out"
        result = mk.run_metaeuk_search(guard, out, cpus=4, limit=limit(), allow_overlaps=False)
        assert result.answered, result.reason
        p = result.run.parameters
        assert (p["calls"], p["predictions"], p["suppressed_representatives"], p["prefilter_splits"]) == (974, 9, 1, 23)
        assert (p["calls_light_set"], p["calls_orthodb"], p["targets_light_set"], p["targets_orthodb"], p["preselected_orthodb_proteins"]) == (8, 966, 8, 966, 966)
        assert p["suppressed"] == [{"key": SUPPRESSED, "bitscore": 2580, "evalue": "0", "exons": 6, "calls_in_group": 633, "overlapped_by": RIVAL}]
        assert p["same_strand_overlaps_allowed"] is False and "left out of the predictions by MetaEuk's same-strand overlap rule" in result.run.note
        for name in ("metaeuk_hits.tsv", "metaeuk_preselection.tsv", "metaeuk_protein_alignments.gff3"):
            assert (out / "evidence" / name).read_text() == (STARSHIP / name).read_text(), name

    def test_a_run_that_asks_for_overlaps_but_gets_a_suppression_fails(self, tmp_path, fake, guard):
        fake.scenario(STARSHIP)
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=4, limit=limit(), allow_overlaps=True)
        assert not result.answered and "--overlap 1 was given" in result.reason
        assert fake.calls_made()[2]["argv"][-4:-2] == ["--overlap", "1"]

    def test_the_policy_asks_for_overlap_1_and_its_switch_turns_it_off(self, tmp_path, fake, guard, monkeypatch):
        fake.scenario()
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=2, limit=limit())  # the policy of T578: on
        assert result.answered and result.run.parameters["same_strand_overlaps_allowed"] is True
        assert fake.calls_made()[2]["argv"][-4:-2] == ["--overlap", "1"]
        assert "--overlap 1: every representative is in the predictions" in result.run.note
        monkeypatch.setitem(TOOL_DEFAULTS["gene_prediction"], "metaeuk_allow_same_strand_overlaps", False)
        off = mk.run_metaeuk_search(guard, tmp_path / "out_off", cpus=2, limit=limit())
        assert off.answered and off.run.parameters["same_strand_overlaps_allowed"] is False
        assert "--overlap" not in fake.calls_made()[-4]["argv"] and "--overlap 1" not in off.run.note

    def test_a_default_run_over_the_output_made_without_overlap_1_fails_naming_the_missing_representative(self, tmp_path, fake, guard):
        """The data of the first Starship has a suppressed representative: under the policy of T578 (``--overlap 1``) that output cannot come from MetaEuk, so
        the runner refuses it instead of recording it as the overlap rule's doing."""
        fake.scenario(STARSHIP)
        result = mk.run_metaeuk_search(guard, tmp_path / "out", cpus=4, limit=limit())
        assert not result.answered and "--overlap 1 was given but 1 representative(s) are not among MetaEuk's predictions" in result.reason


class TestTheSameStarshipWithOverlap1:
    """The real outputs of ``funsuite metaeuk`` on Starship SSB000004.1 with the policy of T578 (``reduceredundancy --overlap 1``, 2026-10-30, policy 1.6.0, 417 s at
    4 threads): the same 974 calls and 10 groups, now 10 predictions. The 6-exon, 2580-bit representative that the default rule dropped is the 10th, and it is in the track."""

    def test_the_calls_and_groups_are_the_runs_without_the_option_and_all_ten_representatives_are_predictions(self):
        hits = overlap1_hits()
        assert (len(hits.calls), len(hits.predictions), len(hits.groups), len(hits.suppressed)) == (974, 10, 10, 0)
        assert hits.suppressed_by == {} and set(hits.groups) == {call.key for call in hits.predictions}
        best = next(call for call in hits.predictions if call.key == SUPPRESSED)
        assert (best.bitscore, best.evalue, len(best.exons), best.start, best.end, best.strand) == (2580, "0", 6, 11146, 15573, "+")
        assert len(hits.groups[SUPPRESSED]) == 633
        rival = next(call for call in hits.predictions if call.key == RIVAL)
        assert rival.start <= best.start and best.start <= rival.end  # the two overlap on the plus strand and both are written

    def test_a_complete_output_is_accepted_whether_or_not_the_option_was_asked_for(self):
        """Nothing is missing from the predictions here, so the reading of the output does not depend on the option; only a missing representative does."""
        args = (
            ev.read_headers_map(STARSHIP / "calls.headersMap.tsv"),
            ev.read_headers_map(OVERLAP1 / "predictions.headersMap.tsv"),
            ev.read_groups(STARSHIP / "groups.tsv"),
            ev.read_cds_rows(OVERLAP1 / "predictions.gff"),
        )
        assert len(ev.assemble_hits(*args).predictions) == len(ev.assemble_hits(*args, allow_overlaps=True).predictions) == 10

    def test_the_track_has_the_six_exon_chain_of_the_best_supported_locus(self):
        hits = overlap1_hits()
        track = ev.format_evm_track(hits.predictions)
        assert track == (OVERLAP1 / "metaeuk_protein_alignments.gff3").read_text()
        rows = track.splitlines()[1:]
        chains = {re.search(r"ID=([^;]+)", line).group(1) for line in rows}
        assert len(chains) == 10 and RIVAL in chains and SUPPRESSED in chains
        assert sum(SUPPRESSED in line for line in rows) == 6  # one row per exon
        assert len(rows) == len(gff_cds_lines(OVERLAP1 / "predictions.gff"))

    def test_the_hits_table_and_the_preselection_mark_all_ten_as_predictions_and_every_group_as_written(self):
        hits = overlap1_hits()
        sources = ev.resolve_sources(hits, dataset_lookup(STARSHIP))
        wanted = {target for target, source in sources.items() if source == "light_set"}
        rows = ev.hit_rows(hits, sources, mk.read_light_set_rows(STARSHIP / "light_set.subset.tsv", wanted))
        assert ev.format_table(ev.HITS_COLUMNS, rows) == (OVERLAP1 / "metaeuk_hits.tsv").read_text()
        assert sum(row["is_prediction"] == "yes" for row in rows) == 10 and all(row["group_written"] == "yes" for row in rows)
        preselected = ev.preselect(hits, sources)
        assert ev.format_preselection(preselected) == (OVERLAP1 / "metaeuk_preselection.tsv").read_text()
        assert len(preselected) == 966 and sum(row.is_prediction for row in preselected) == 10
        # the pre-selection is the run without the option's but for the one flag: 633 calls and one protein now lie in a written group
        before = (STARSHIP / "metaeuk_preselection.tsv").read_text().splitlines()
        after = (OVERLAP1 / "metaeuk_preselection.tsv").read_text().splitlines()
        assert [i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b] == [1] and before[1].endswith("no") and after[1].endswith("yes")

    def test_the_runner_under_the_default_policy_writes_the_ten_predictions_and_says_nothing_was_left_out(self, tmp_path, fake, guard):
        fake.scenario(STARSHIP, files={
            "calls.headersMap.tsv": str(STARSHIP / "calls.headersMap.tsv"),
            "groups.tsv": str(STARSHIP / "groups.tsv"),
            "predictions.headersMap.tsv": str(OVERLAP1 / "predictions.headersMap.tsv"),
            "predictions.gff": str(OVERLAP1 / "predictions.gff"),
        })
        out = tmp_path / "out"
        result = mk.run_metaeuk_search(guard, out, cpus=4, limit=limit())
        assert result.answered, result.reason
        p = result.run.parameters
        assert (p["calls"], p["predictions"], p["suppressed_representatives"], p["suppressed"], p["same_strand_overlaps_allowed"]) == (974, 10, 0, [], True)
        assert fake.calls_made()[2]["argv"][-4:-2] == ["--overlap", "1"] and "left out of the predictions" not in result.run.note
        for name in ("metaeuk_hits.tsv", "metaeuk_preselection.tsv", "metaeuk_protein_alignments.gff3"):
            assert (out / "evidence" / name).read_text() == (OVERLAP1 / name).read_text(), name


# --------------------------------------------------------------------------------------------------------------------
# The command, the strategy registry and the workflow side


class TestTheCommand:
    @pytest.fixture(autouse=True)
    def _preflight(self, monkeypatch):
        self.checked: list[str] = []
        monkeypatch.setattr(cli, "ensure_tool_ready", lambda tool, **kwargs: self.checked.append(tool))

    def _main(self, capsys, tmp_path, *argv: str):
        logs = tmp_path / f"logs{len(list(tmp_path.glob('logs*')))}"
        code = main([*argv, "--log-dir", str(logs)])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    def test_funsuite_metaeuk_verifies_its_tools_runs_the_search_and_says_what_it_wrote(self, capsys, tmp_path, fake):
        fake.scenario()
        out = tmp_path / "out"
        code, stdout, stderr = self._main(capsys, tmp_path, "metaeuk", "--assembly", str(FRAGMENT), "--output-dir", str(out), "--cpus", "2")
        assert code == 0, stderr
        assert self.checked == ["metaeuk", "gene_evidence"] == list(METAEUK_TOOLS)
        assert "Step 0/5 — Gene Prediction" in stdout and "16 call(s) in 2 prediction(s)" in stdout and "upstream:metaeuk@7.bba0d80" in stdout
        assert "metaeuk_preselection.tsv" in stdout and "metaeuk_protein_alignments.gff3" in stdout
        assert "never genes" in stderr and "funsuite gene-prediction" in stderr
        assert (out / "evidence" / "metaeuk_hits.tsv").is_file() and not (out / "candidates").exists()
        assert (tmp_path / "logs0").is_dir()

    def test_a_failed_search_fails_the_step_with_exit_1_and_the_reason(self, capsys, tmp_path, fake):
        fake.scenario(exit={"predictexons": 2}, stderr={"predictexons": "MetaEuk exploded\n"})
        code, stdout, stderr = self._main(capsys, tmp_path, "metaeuk", "--assembly", str(FRAGMENT), "--output-dir", str(tmp_path / "out"))
        assert code == 1 and "MetaEuk failed" in stderr and "MetaEuk exploded" in stderr
        assert "Step 0/5 failed — Gene Prediction" in stdout

    def test_a_refused_input_stops_at_the_guard(self, capsys, tmp_path, fake):
        fake.scenario()
        code, _, stderr = self._main(capsys, tmp_path, "metaeuk", "--assembly", str(FIXTURES / "synthetic_two_records.fasta"), "--output-dir", str(tmp_path / "o"))
        assert code == 1 and "2 records" in stderr and fake.calls_made() == []

    def test_the_command_needs_one_input_and_an_output_dir(self, capsys, tmp_path):
        for argv in (["metaeuk"], ["metaeuk", "--assembly", "x.fa"], ["metaeuk", "folder", "--assembly", "x.fa", "--output-dir", "o"]):
            with pytest.raises(SystemExit) as stop:
                main([*argv, "--log-dir", str(tmp_path / "l")])
            assert stop.value.code == 2
            capsys.readouterr()

    def test_the_command_takes_its_time_limit_from_the_table_and_offers_no_intron_option(self):
        parser = build_parser()
        assert parser.parse_args(["metaeuk", "f", "--output-dir", "o"]).timeout_min == TOOL_TIMEOUTS_MIN["metaeuk"] == 1440
        subparser = next(action for action in parser._actions if hasattr(action, "choices") and action.choices and "metaeuk" in action.choices).choices["metaeuk"]
        assert "--min-intron" not in subparser.format_help() and "intron" not in " ".join(option for action in subparser._actions for option in action.option_strings)


class TestTheStrategies:
    def test_the_default_strategy_needs_the_search_tools_and_no_single_predictor_strategy_is_metaeuk(self):
        assert METAEUK_TOOLS == ("metaeuk", "gene_evidence")
        combined = STRATEGY_TOOLS["combined"]  # later cards add predictors and miniprot's tools (T558): it holds the search tools, each once
        assert set(METAEUK_TOOLS) <= set(combined) and len(combined) == len(set(combined))
        assert "metaeuk" not in STRATEGY_TOOLS and "metaeuk" not in PREDICTOR_RUNNERS


class TestTheWorkflowSide:
    @pytest.fixture(autouse=True)
    def _scripts_on_the_path(self, monkeypatch):
        monkeypatch.syspath_prepend(str(REPO_ROOT / "workflow" / "scripts"))

    def test_the_adapter_is_registered_and_runs_funsuite_metaeuk(self, tmp_path):
        from unittest import mock

        from factory import ToolAdapterFactory

        assert "metaeuk" in ToolAdapterFactory.list_tools()
        adapter = ToolAdapterFactory.get_adapter("metaeuk", timeout_min=45)
        source = tmp_path / "starship.fa"
        source.write_text(">s\nACGT\n")
        with mock.patch.object(adapter, "_execute_command") as execute:
            result = adapter.run(source, tmp_path / "out", config={"max_sequence_bp": 5000}, threads=3, log_file=tmp_path / "logs" / "metaeuk.log")
        command = execute.call_args.args[0]
        assert command[:3] == ["funsuite", "metaeuk", "--assembly"] and command[-2:] == ["--log-dir", str(tmp_path / "logs")]
        args = build_parser().parse_args(command[1:])
        assert (args.command, args.cpus, args.timeout_min, args.max_sequence_bp, args.assembly) == ("metaeuk", 3, 45.0, 5000, str(source))
        assert result == tmp_path / "out" / "evidence" / "metaeuk_preselection.tsv"
        with mock.patch.object(adapter, "_execute_command") as execute:
            adapter.run(tmp_path, tmp_path / "out2", threads=None)
        assert execute.call_args.args[0][:4] == ["funsuite", "metaeuk", str(tmp_path), "--output-dir"] and "--cpus" not in execute.call_args.args[0]


# --------------------------------------------------------------------------------------------------------------------
# The integration tier: the real MetaEuk 7.bba0d80


def _metaeuk_env() -> Path | None:
    value = os.environ.get("FUNSUITE_METAEUK_ENV")
    if not value:
        return None
    prefix = Path(value)
    prefix = prefix.parent if prefix.name == "bin" else prefix
    return prefix if (prefix / "bin" / "metaeuk").is_file() else None


@pytest.fixture(scope="module")
def real_database(tmp_path_factory):
    """A MetaEuk database of the 16 proteins the 60 kb fragment hits, made by the real ``metaeuk createdb`` of the helper environment."""
    environment = _metaeuk_env()
    if environment is None:
        pytest.skip("FUNSUITE_METAEUK_ENV does not name a helper environment with metaeuk (funsuite setup --tools metaeuk)")
    previous = os.environ.get("FUNSUITE_METAEUK_ENV")
    os.environ["FUNSUITE_METAEUK_ENV"] = str(environment)
    try:
        prefix = tmp_path_factory.mktemp("metaeuk-real") / "db" / "targetDB"
        mk.create_database([LIGHT / "targets.faa"], prefix, seconds=300)
        yield prefix
    finally:
        if previous is None:
            os.environ.pop("FUNSUITE_METAEUK_ENV", None)
        else:
            os.environ["FUNSUITE_METAEUK_ENV"] = previous


@pytest.mark.integration
class TestTheRealMetaeuk:
    """The real MetaEuk on the 60 kb fragment against a database made of the 16 proteins it hits (seconds): the outputs are the committed ones
    in what MetaEuk decides (the E-values depend on the size of the database, the rest does not), and 1 and 4 threads write the same bytes."""

    @pytest.fixture(autouse=True)
    def _installed(self, real_database, monkeypatch):
        monkeypatch.setenv("FUNSUITE_METAEUK_ENV", str(_metaeuk_env()))
        monkeypatch.setattr(mk, "metaeuk_database_prefix", lambda root=None: real_database)
        monkeypatch.setattr(mk, "light_table_path", lambda root=None: LIGHT / "light_set.subset.tsv")
        monkeypatch.setattr(mk, "evidence_problems", lambda root=None, deep=False: [])
        monkeypatch.setattr(mk, "check_database_order", lambda: None)
        monkeypatch.setattr(mk, "database_provenance", lambda: {"prefix": "test", "inputs": []})

    def _search(self, tmp_path, name, threads):
        guard = check_single_sequence_input(FRAGMENT, 1_192_580)
        result = mk.run_metaeuk_search(guard, tmp_path / name, cpus=threads, limit=TimeLimit.start("metaeuk", 20, tool="MetaEuk integration"))
        assert result.answered, result.reason
        return result

    def test_the_search_finds_the_committed_predictions_and_the_calls_of_the_committed_targets(self, tmp_path):
        result = self._search(tmp_path, "one", 2)
        committed = light_hits()

        def essentials(calls):
            return sorted((c.target_id, c.strand, c.bitscore, [(e.start, e.end, e.cds_start, e.cds_end) for e in c.exons]) for c in calls)

        assert essentials(result.hits.predictions) == essentials(committed.predictions)
        assert essentials(result.hits.calls) == essentials(committed.calls)
        assert result.run.parameters["effective_options"]["min_intron"] == "15" and result.run.version == "7.bba0d80"
        assert (tmp_path / "one" / "evidence" / "metaeuk_protein_alignments.gff3").read_text().splitlines()[1:] and not (tmp_path / "one" / "candidates").exists()

    def test_one_and_four_threads_write_the_same_bytes(self, tmp_path):
        one = self._search(tmp_path, "t1", 1)
        four = self._search(tmp_path, "t4", 4)
        for name in ("metaeuk_hits.tsv", "metaeuk_preselection.tsv", "metaeuk_protein_alignments.gff3"):
            assert (tmp_path / "t1" / "evidence" / name).read_bytes() == (tmp_path / "t4" / "evidence" / name).read_bytes(), name
        for name in ("predictions.fas", "predictions.codon.fas", "predictions.headersMap.tsv", "predictions.gff", "calls.headersMap.tsv", "groups.tsv"):
            assert (tmp_path / "t1" / "raw" / "metaeuk" / name).read_bytes() == (tmp_path / "t4" / "raw" / "metaeuk" / name).read_bytes(), name
        assert one.run.parameters["threads"] == 1 and four.run.parameters["threads"] == 4

    def test_the_real_binary_still_refuses_nothing_it_is_not_asked_and_prints_the_table_the_runner_reads(self, tmp_path):
        result = self._search(tmp_path, "table", 2)
        effective = result.run.parameters["effective_options"]
        assert effective["max_intron"] == "10000" and effective["metaeuk_eval"] == "0.001" and effective["metaeuk_tcov"] == "0.5"
        assert effective["split_memory_limit"] == "5G" and effective["threads"] == "2"

    def test_a_sequence_with_no_homologue_is_an_answer(self, tmp_path):
        guard = check_single_sequence_input(FIXTURES / "synthetic_single.fasta", 1_192_580)
        result = mk.run_metaeuk_search(guard, tmp_path / "none", cpus=2, limit=TimeLimit.start("metaeuk", 20, tool="MetaEuk integration"))
        assert result.answered and result.run.parameters["calls"] == 0
        assert (tmp_path / "none" / "evidence" / "metaeuk_protein_alignments.gff3").read_text() == "##gff-version 3\n"
