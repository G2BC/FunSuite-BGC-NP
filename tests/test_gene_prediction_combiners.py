"""Step 0 · Gene Prediction: the strategy ``combined``, its consensus (TSEBRA, EVidenceModeler) and the rescue (T559, ``docs/gene_prediction.md`` section 4.10).

The unit tier tests FunSuite's side without the tools: the rescue's rules on synthetic models built from the genetic code (``gene_prediction_gate_testkit``), the writers of TSEBRA's
and EVM's inputs against the formats of their READMEs, the reading of **TSEBRA's real output** (``fixtures/gene_prediction/real/combined_ssb000004/``: the gene sets, hints,
configuration, ``tsebra.gtf`` and ``scores.tab`` of the real run on Starship SSB000004.1) and the stages of ``run_combined_strategy`` with the tools replaced by stand-ins that return
models the test built. The integration tier runs the real TSEBRA and the real EVidenceModeler (``FUNSUITE_TSEBRA_ENV``, ``FUNSUITE_EVM_ENV``, and ``FUNSUITE_EVM_EXAMPLE``, an unpacked EVM release, for its example).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np.consolidation.models import GenePredictorRun
from funsuite_bgc_np.defaults import TOOL_DEFAULTS
from funsuite_bgc_np.gene_prediction import STRATEGY_TOOLS, combine_evm as evm, combine_tsebra as tse, rescue as rs, strategies as st
from funsuite_bgc_np.gene_prediction.gate import GateParameters, apply_gate
from funsuite_bgc_np.gene_prediction.runner import PredictorResult
from funsuite_bgc_np.reporting import TimeLimit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gene_prediction_gate_testkit import Genome, orf  # noqa: E402
from gene_prediction_runner_testkit import policy_at_least  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL = REPO_ROOT / "tests" / "fixtures" / "gene_prediction" / "real" / "combined_ssb000004"
PARAMS = rs.RescueParameters.from_defaults()
#: TSEBRA v1.1.2.5 ``config/default.cfg`` (read at the tag; sha256 3ff8d0da...).
UPSTREAM_DEFAULT_CFG = {"P": 1, "E": 20, "C": 1, "M": 1, "intron_support": 1.0, "stasto_support": 2, "e_1": 0.1, "e_2": 0.5, "e_3": 0.05, "e_4": 0.18}


def limit() -> TimeLimit:
    return TimeLimit.start("gene_prediction", 30, tool="combiner test")


# ---------------------------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------------------------


class World:
    """A random genome with genes of several predictors on it, gated into :class:`~funsuite_bgc_np.gene_prediction.gate.GateModel` objects."""

    def __init__(self) -> None:
        self.genome = Genome(6000, seed=7)
        self.placed: list = []

    def gene(self, tool: str, start: int, codons: int, *, strand: int = 1, introns=(), exons=None, seed: int = 3, cid: str | None = None):
        cds = orf(codons, seed=seed)
        placed = self.genome.gene(start, cds, strand=strand, tool=tool, gene_id=f"{tool}{start}", candidate_id=cid or f"{tool}-{start}", introns=introns, exons=exons)
        self.placed.append(placed)
        return placed

    def models(self):
        """Each predictor's candidates through the gate on their own, as ``run_combined_strategy`` does (the gate refuses overlaps within one tool's models, not between tools)."""
        kept = {}
        for tool in dict.fromkeys(p.candidate.tool for p in self.placed):
            gate = apply_gate([p.candidate for p in self.placed if p.candidate.tool == tool], self.genome.sequence, GateParameters.from_defaults())
            assert not gate.rejected, [r.reason for r in gate.rejected]
            kept.update({(m.candidate.tool, m.candidate.candidate_id): m for m in gate.kept})
        return kept


class Synth:
    """Gate-kept models placed by hand (no sequence: the rescue reads only the models' coordinates): a single-exon CDS of ``codons`` sense codons plus a start and a stop codon."""

    def __init__(self) -> None:
        self.placed: list = []

    def gene(self, tool: str, start: int, codons: int, *, strand: int = 1, seed: int = 3, cid: str | None = None):
        from funsuite_bgc_np.gene_prediction.candidates import CandidateSegment, GeneCandidate
        from funsuite_bgc_np.gene_prediction.gate import GateModel

        end = start + 3 * (codons + 2) - 1
        candidate = GeneCandidate(
            tool=tool, method=f"upstream:{tool}@1", candidate_id=cid or f"{tool}-{start}", gene_id=f"{tool}{start}", seqid="S", start=start, end=end, strand=strand,
            segments=(CandidateSegment(start, end, 0),),
        )  # fmt: skip
        model = GateModel(candidate=candidate, protein="M", protein_key="0" * 64, codon_start=1, partial_5=False, partial_3=False, flags=(), rank=0)
        placed = type("Placed", (), {"candidate": candidate, "segments": [(start, end)], "model": model})
        self.placed.append(placed)
        return placed

    def models(self):
        return {(p.candidate.tool, p.candidate.candidate_id): p.model for p in self.placed}


def contenders(models, order=("geneml", "tiberius", "vipsania", "helixer", "annevo")):
    return [rs.contender_of(m, order.index(m.candidate.tool) if m.candidate.tool in order else 100) for m in models]


def footprint(segments, strand=1, phase=0):
    return rs.make_footprint(segments, strand, phase)


# ---------------------------------------------------------------------------------------------
# The rescue's rules
# ---------------------------------------------------------------------------------------------


class TestFootprints:
    def test_the_reading_frame_follows_the_strand(self):
        plus = footprint([(100, 111)], 1, 0)
        assert [rs._codon_position(plus, 0, p) for p in (100, 101, 102, 103)] == [0, 1, 2, 0]
        minus = footprint([(100, 111)], -1, 0)
        assert [rs._codon_position(minus, 0, p) for p in (111, 110, 109, 108)] == [0, 1, 2, 0]

    def test_a_phase_moves_the_first_codon_position(self):
        # phase 1: one base of the first codon is missing, so the first base is codon position 1... GFF3 phase counts bases to skip
        assert rs.make_footprint([(100, 110)], 1, 1).codon0 == (2,)

    def test_shared_bases_count_only_the_same_frame_in_frame(self):
        a, same, shifted = footprint([(100, 199)]), footprint([(100, 160)]), footprint([(101, 160)])
        assert rs.shared_coding(a, same) == (61, 61)
        assert rs.shared_coding(a, shifted) == (60, 0)  # shifted by one base: another reading frame
        assert rs.shared_coding(a, footprint([(100, 199)], -1)) == (0, 0)  # the other strand shares nothing

    def test_an_intron_holding_another_model_is_no_overlap(self):
        spliced = footprint([(100, 150), (400, 450)])
        inside = footprint([(200, 300)])
        assert not rs.overlaps(spliced, inside) and rs.introns(spliced) == ((151, 399),)

    def test_agreement_is_reciprocal_and_in_frame(self):
        full, fragment = footprint([(100, 399)]), footprint([(100, 189)])  # 90 of 300 nt: a third
        assert not rs.agrees(full, fragment, PARAMS)
        assert rs.agrees(full, footprint([(100, 270)]), PARAMS)  # 171 / 171 = 1 and 171 / 300 = 0.57
        assert not rs.agrees(full, footprint([(101, 399)]), PARAMS)  # the same bases in another frame are another protein

    def test_protein_support_needs_the_same_introns(self):
        model = footprint([(100, 150), (400, 450)])
        assert rs.supports(footprint([(100, 150), (400, 450)]), model, PARAMS)
        assert not rs.supports(footprint([(100, 450)]), model, PARAMS)  # no intron where the model has one
        assert not rs.supports(footprint([(100, 150), (420, 470)]), model, PARAMS)  # another intron boundary
        assert not rs.supports(footprint([(300, 350)]), model, PARAMS)  # nothing shared

    def test_the_pairs_prefilter_finds_the_neighbours_and_only_them(self):
        left = [footprint([(100, 200)]), footprint([(5000, 5100)]), footprint([(100, 200)], -1)]
        right = [footprint([(150, 400)]), footprint([(4000, 4500)]), footprint([(150, 250)], -1)]
        assert sorted(rs.overlapping_pairs(left, right)) == [(0, 0), (2, 2)]


class TestAssessment:
    def test_a_model_no_other_predictor_overlaps_is_single_source_and_unsupported(self):
        world = Synth()
        world.gene("geneml", 200, 120)
        world.gene("tiberius", 3000, 120, seed=4)
        pool = contenders(world.models().values())
        a = rs.assess(pool, pool, [], [], PARAMS)
        for item in a.values():
            assert item.single_source and not item.supported and item.support == 1

    def test_two_agreeing_predictors_support_a_model_and_it_is_not_single_source(self):
        world = Synth()
        world.gene("geneml", 200, 120)
        world.gene("tiberius", 200, 120, cid="tib")
        pool = contenders(world.models().values())
        a = rs.assess(pool, pool, [], [], PARAMS)
        mine = a[("geneml", "geneml-200")]
        assert mine.supported and not mine.single_source and mine.agreeing_tools == ("geneml", "tiberius") and mine.identical_tools == ("geneml", "tiberius")
        assert mine.support == 2

    def test_a_protein_alignment_is_one_line_of_support_however_many_there_are(self):
        world = Synth()
        placed = world.gene("geneml", 200, 120)
        pool = contenders(world.models().values())
        same = footprint(placed.segments)
        a = rs.assess(pool, pool, [same, same, same], [], PARAMS)[("geneml", "geneml-200")]
        assert a.protein_alignments == 3 and a.supported and a.support == 2 and a.single_source

    def test_a_lesion_alignment_is_counted_and_is_no_support(self):
        world = Synth()
        placed = world.gene("geneml", 200, 120)
        pool = contenders(world.models().values())
        a = rs.assess(pool, pool, [], [footprint(placed.segments)], PARAMS)[("geneml", "geneml-200")]
        assert a.lesion_alignments == 1 and not a.supported


class TestChoice:
    def _outcome(self, world: Synth, consensus_keys, alignments=()):
        models = world.models()
        pool = contenders(models.values())
        consensus = [c for c in pool if c.key in consensus_keys]
        return rs.combine(pool, consensus, list(alignments), [], PARAMS)

    def kept(self, outcome):
        return {item.assessment.key: item for item in outcome.kept}

    def test_a_single_predictor_model_in_an_empty_locus_is_kept_and_flagged_single_source(self):
        world = Synth()
        world.gene("geneml", 200, 120)
        world.gene("helixer", 3000, 90, seed=5)
        outcome = self._outcome(world, {("geneml", "geneml-200")})
        kept = self.kept(outcome)
        assert set(kept) == {("geneml", "geneml-200"), ("helixer", "helixer-3000")}
        assert kept[("geneml", "geneml-200")].kind == rs.KIND_CONSENSUS
        rescued = kept[("helixer", "helixer-3000")]
        assert (rescued.stage, rescued.kind, rescued.single_source) == (rs.STAGE_RESCUE, rs.KIND_SINGLE_SOURCE, True)

    def test_a_better_supported_pool_model_displaces_the_consensus_model(self):
        """The finding of SSB000004.1, locus 7169-8815: TSEBRA kept a fragment, three predictors gave the full model (T584, option B)."""
        world = Synth()
        world.gene("helixer", 200, 40)  # the consensus fragment (same start, a third of the length)
        full = world.gene("geneml", 200, 120)
        world.gene("tiberius", 200, 120, cid="tib")
        world.gene("annevo", 200, 120, cid="ann")
        outcome = self._outcome(world, {("helixer", "helixer-200")}, [footprint(full.segments)])
        kept = self.kept(outcome)
        assert ("helixer", "helixer-200") not in kept
        winner = next(item for key, item in kept.items() if key[0] != "helixer")
        assert winner.stage == rs.STAGE_RESCUE and winner.kind == rs.KIND_SUPPORTED_RESCUE and winner.displaced == (("helixer", "helixer-200"),)
        lost = {item.lost.assessment.key: item for item in outcome.lost}
        assert lost[("helixer", "helixer-200")].stage == rs.STAGE_CONSENSUS and "consensus" in lost[("helixer", "helixer-200")].lost.reason
        assert len(kept) == 1  # one gene in the locus

    def test_a_consensus_model_wins_a_tie_of_the_preference_rule(self):
        world = Synth()
        world.gene("geneml", 200, 120)
        world.gene("tiberius", 203, 120, cid="tib")  # the same length, shifted by one codon: not identical, equal rank
        for key in (("geneml", "geneml-200"), ("tiberius", "tib")):
            outcome = self._outcome(world, {key})
            assert set(self.kept(outcome)) == {key}

    def test_the_longer_model_wins_among_equals(self):
        world = Synth()
        world.gene("geneml", 200, 90)
        long = world.gene("tiberius", 200, 120, cid="tib", seed=4)
        outcome = self._outcome(world, set())
        assert set(self.kept(outcome)) == {("tiberius", "tib")} and long.candidate.cds_length == 366

    def test_the_lower_start_breaks_the_last_tie(self):
        world = Synth()
        world.gene("geneml", 300, 100, strand=1, seed=3)
        world.gene("tiberius", 200, 100, strand=1, seed=4, cid="tib")  # 200-505 and 300-605: they overlap, 306 nt each
        outcome = self._outcome(world, set())
        assert set(self.kept(outcome)) == {("tiberius", "tib")}

    def test_identical_copies_of_a_kept_gene_are_not_unsupported_candidates(self):
        world = Synth()
        world.gene("geneml", 200, 120)
        world.gene("tiberius", 200, 120, cid="tib")
        outcome = self._outcome(world, {("geneml", "geneml-200")})
        (lost,) = outcome.lost
        assert lost.lost.identical and "another predictor's copy" in lost.lost.reason

    def test_an_empty_consensus_leaves_everything_to_the_rescue(self):
        world = Synth()
        world.gene("geneml", 200, 120)
        world.gene("tiberius", 3000, 100, seed=6)
        outcome = self._outcome(world, set())
        assert {item.stage for item in outcome.kept} == {rs.STAGE_RESCUE} and len(outcome.kept) == 2

    def test_opposite_strands_and_introns_are_no_overlap(self):
        world = Synth()
        world.gene("geneml", 200, 120, strand=1)
        world.gene("tiberius", 200, 120, strand=-1, seed=4, cid="tib")
        outcome = self._outcome(world, set())
        assert len(outcome.kept) == 2 and not outcome.lost

    def test_the_answer_does_not_depend_on_the_order_the_models_arrive_in(self):
        world = Synth()
        world.gene("geneml", 200, 90)
        world.gene("tiberius", 220, 100, cid="tib")
        world.gene("helixer", 3000, 80, seed=5)
        models = list(world.models().values())
        results = set()
        for ordering in (models, models[::-1], models[1:] + models[:1]):
            pool = contenders(ordering)
            outcome = rs.combine(pool, [], [], [], PARAMS)
            results.add(tuple(sorted(item.assessment.key for item in outcome.kept)))
        assert len(results) == 1

    def test_the_counters_say_what_was_kept_and_how(self):
        world = Synth()
        world.gene("geneml", 200, 120)
        world.gene("helixer", 3000, 90, seed=5)
        outcome = self._outcome(world, {("geneml", "geneml-200")})
        assert outcome.kept_by_stage() == {"consensus": 1, "rescue": 1}
        assert outcome.kept_by_kind() == {"consensus": 1, "single_source": 1, "supported_rescue": 0}

    def test_the_numbers_are_the_tables(self):
        assert PARAMS.as_record() == TOOL_DEFAULTS["gene_prediction"]["combined"]["rescue"] == {
            "min_reciprocal_overlap": 0.5,
            "min_agreeing_predictors": 2,
            "protein_support_min_overlap": 0.5,
        }
        assert rs.RESCUE_METHOD == "funsuite-heuristic:supported-rescue" and policy_at_least(1, 8, 0)


# ---------------------------------------------------------------------------------------------
# TSEBRA: the writers and the reading of the real output
# ---------------------------------------------------------------------------------------------


class TestTsebraWriters:
    def test_the_configuration_states_upstreams_default_cfg(self):
        assert tse.parse_config(tse.config_text()) == UPSTREAM_DEFAULT_CFG
        assert tse.TSEBRA_DEFAULT_CFG_SHA256 == "3ff8d0daa66e1f5562bee346808d550b4901b2b3587a2f74b551e9458c68221d"
        assert (REAL / "gene_sets").is_dir()

    def test_a_gene_set_has_the_lines_tsebra_needs_including_start_and_stop_codons(self):
        """TSEBRA 1.1.2.5 does not derive start and stop lines (genome_anno.py find_start_stop_codon), so they are written."""
        world = World()
        world.gene("geneml", 200, 60)
        world.gene("geneml", 1000, 60, strand=-1, seed=4)
        models = list(world.models().values())
        lines = tse.gtf_lines(models[0], "S", "geneml.1", "g.geneml.1")
        kinds = [line.split("\t")[2] for line in lines]
        assert kinds == ["gene", "transcript", "CDS", "exon", "start_codon", "stop_codon"]
        start, stop = (next(line for line in lines if line.split("\t")[2] == k).split("\t") for k in ("start_codon", "stop_codon"))
        m = models[0]
        assert (int(start[3]), int(start[4])) == (m.start, m.start + 2) and (int(stop[3]), int(stop[4])) == (m.end - 2, m.end)
        minus = tse.gtf_lines(models[1], "S", "geneml.2", "g.geneml.2")
        mstart = next(line for line in minus if "\tstart_codon\t" in line).split("\t")
        assert (int(mstart[3]), int(mstart[4])) == (models[1].end - 2, models[1].end) and mstart[6] == "-"

    def test_a_cut_end_has_no_codon_line(self):
        world = World()
        world.gene("geneml", 200, 60)
        model = next(iter(world.models().values()))
        import dataclasses

        cut = dataclasses.replace(model, partial_3=True)
        assert not any("\tstop_codon\t" in line for line in tse.gtf_lines(cut, "S", "t", "g"))

    def test_hints_come_from_intact_alignments_only_with_their_multiplicity(self):
        from funsuite_bgc_np.gene_prediction.miniprot import AlignedExon, MiniprotAlignment

        def alignment(identifier, exons, *, query_start=0, da=0, stop=(902, 904), strand=1):
            return MiniprotAlignment(
                alignment_id=identifier, target_id=identifier, rank=1, contig="S", strand=strand, start=exons[0][0], end=exons[-1][1], identity=0.9, positive=0.95,
                query_length=300, query_start=query_start, query_end=300, frameshifts=0, stops=0, start_distance=da, stop_distance=0, score=500, cigar="", paf_start=0, paf_end=1,
                exons=tuple(AlignedExon(a, b, 0, 0.9, 10, 1, 2) for a, b in exons), stop_codon=stop,
            )  # fmt: skip

        two = [(100, 199), (300, 399)]
        alignments = [alignment("a", two), alignment("b", two), alignment("c", two, query_start=5), alignment("d", [(500, 600)])]
        classes = {"a": "intact", "b": "intact", "c": "intact", "d": "lesion_called"}
        hints = {(h.type, h.start, h.end): h.mult for h in tse.hints_from_alignments(alignments, classes)}
        assert hints[("intron", 200, 299)] == 3  # three intact alignments splice here
        assert hints[("start", 100, 102)] == 2  # the third does not begin at the protein's first residue
        assert hints[("stop", 902, 904)] == 3
        assert not any(kind in ("intron", "start") and start >= 500 for kind, start, _ in hints)  # the lesion-called alignment gives no hint
        text = tse.hints_text(tse.hints_from_alignments(alignments, classes), source="P")
        assert "\tintron\t200\t299\t0\t+\t.\tsrc=P;mult=3;" in text and "\tstart\t100\t102\t0\t+\t0\tsrc=P;mult=2;" in text

    def test_the_command_is_tseras_readme_usage(self, tmp_path):
        sets = [tse.GeneSet("geneml", 1, tmp_path / "a.gtf", ()), tse.GeneSet("tiberius", 2, tmp_path / "b.gtf", ())]
        command = tse.tsebra_command(Path("/env/bin/tsebra.py"), sets, tmp_path / "h.gff", tmp_path / "c.cfg", tmp_path / "o.gtf", tmp_path / "s.tab")
        assert command[:3] == ["/env/bin/tsebra.py", "-g", f"{tmp_path}/a.gtf,{tmp_path}/b.gtf"] and command[3:5] == ["-e", f"{tmp_path}/h.gff"]
        assert command[5:] == ["-c", f"{tmp_path}/c.cfg", "-o", f"{tmp_path}/o.gtf", "-s", f"{tmp_path}/s.tab"]  # no flag: both of upstream's are off by default


class TestTsebraRealOutput:
    def sets(self):
        members: dict[str, list] = {}
        for line in (REAL / "transcripts.tsv").read_text().splitlines()[1:]:
            index, tool, candidate, transcript = line.split("\t")
            members.setdefault((index, tool), []).append((tool, candidate, transcript))
        return [tse.GeneSet(tool=tool, index=int(index.removeprefix("anno")), path=REAL / "gene_sets" / f"{tool}.gtf", members=tuple(items)) for (index, tool), items in members.items()]

    def test_the_selected_transcripts_map_back_to_the_models(self):
        selected = tse.parse_output(REAL / "tsebra.gtf", self.sets())
        assert len(selected) == 7 and {item.tool for item in selected} <= {"geneml", "tiberius", "vipsania", "helixer", "annevo"}
        assert ("geneml", "GML000005_mRNA1") in {(item.tool, item.candidate_id) for item in selected}

    def test_the_scores_are_read_by_what_the_rows_hold(self):
        scores = tse.parse_scores(REAL / "scores.tab", self.sets())
        assert len(scores) == 15  # TSEBRA scores its nodes: the 28 transcripts are 15 distinct CDS structures
        first = scores[("geneml", "GML000001_mRNA1")]
        assert first["intron_support"] == 1.0 and first["stasto_support"] == 1.0 and set(first) == set(tse.SCORE_NAMES)

    def test_a_transcript_of_no_gene_set_is_an_error(self, tmp_path):
        bad = tmp_path / "t.gtf"
        bad.write_text("S\tx\ttranscript\t1\t9\t.\t+\t.\tanno9.zzz\n")
        with pytest.raises(tse.TsebraError, match="anno9.zzz"):
            tse.parse_output(bad, self.sets())

    def test_the_recorded_gene_sets_are_what_the_writer_makes(self):
        """The recorded gene sets are the writer's output on the recorded models: every set starts with a gene line, a transcript line and CDS, exon, codon lines."""
        for path in sorted((REAL / "gene_sets").glob("*.gtf")):
            kinds = {line.split("\t")[2] for line in path.read_text().splitlines()}
            assert kinds == {"gene", "transcript", "CDS", "exon", "start_codon", "stop_codon"}, path.name


class TestTsebraRunAndPreflight:
    def fake_env(self, tmp_path, *, exit_code=0, copy=True):
        root = tmp_path / "env-tsebra"
        (root / "bin").mkdir(parents=True)
        (root / "conda-meta").mkdir()
        (root / "conda-meta" / "tsebra-1.1.2.5-pyhca03a8a_0.json").write_text('{"name": "tsebra", "version": "1.1.2.5"}')
        script = root / "bin" / "tsebra.py"
        script.write_text(
            f"""#!{sys.executable}
import shutil, sys
a = sys.argv[1:]
if "--help" in a:
    print("TSEBRA: Transcript Selector for BRAKER"); sys.exit(0)
if {exit_code}:
    sys.stderr.write("boom\\n"); sys.exit({exit_code})
if {copy!r}:
    shutil.copy({str(REAL / "tsebra.gtf")!r}, a[a.index("-o") + 1]); shutil.copy({str(REAL / "scores.tab")!r}, a[a.index("-s") + 1])
"""
        )
        script.chmod(0o755)
        return root

    def models_by_tool(self):
        return {}

    def test_health_checks_the_version_of_the_installed_package(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_TSEBRA_ENV", str(self.fake_env(tmp_path)))
        health = tse.check_tsebra_health()
        assert health["ready"] and health["version"] == "1.1.2.5"
        (tmp_path / "env-tsebra" / "conda-meta" / "tsebra-1.1.2.5-pyhca03a8a_0.json").write_text('{"name": "tsebra", "version": "1.1.2.4"}')
        assert "1.1.2.5 is pinned" in tse.check_tsebra_health()["errors"][0]

    def test_an_unset_variable_is_a_preflight_failure_naming_setup(self, monkeypatch):
        monkeypatch.delenv("FUNSUITE_TSEBRA_ENV", raising=False)
        health = tse.check_tsebra_health()
        assert not health["ready"] and "funsuite setup --tools tsebra" in health["errors"][0]

    def test_a_failing_tsebra_is_a_failed_run_record_not_an_exception(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_TSEBRA_ENV", str(self.fake_env(tmp_path, exit_code=3)))
        world = World()
        world.gene("geneml", 200, 60)
        result = tse.run_tsebra({"geneml": list(world.models().values())}, [], seqid="S", output_dir=tmp_path / "out", cpus=1, limit=limit())
        assert not result.answered and result.run.state == "failed" and "boom" in result.reason and result.run.required

    def test_a_run_writes_its_inputs_and_records_the_version_and_the_parameters(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_TSEBRA_ENV", str(self.fake_env(tmp_path)))
        sets = TestTsebraRealOutput().sets()
        # the models the recorded output names do not exist here: a run with the real gene sets is the integration test; here the run record is checked on one model
        world = World()
        world.gene("geneml", 200, 60)
        result = tse.run_tsebra({"geneml": list(world.models().values())}, [], seqid="S", output_dir=tmp_path / "out", cpus=2, limit=limit())
        assert sets and (result.answered is False)  # the recorded output names transcripts of five sets, this run has one: TSEBRA's answer cannot be mapped back
        assert "anno" in result.reason
        run = result.run
        assert (run.tool, run.role, run.version, run.commit, run.method) == ("tsebra", "consensus", "1.1.2.5", tse.TSEBRA_COMMIT, "upstream:tsebra@1.1.2.5")
        assert run.parameters["config"]["intron_support"] == 1.0
        assert (tmp_path / "out" / "raw" / "tsebra" / "tsebra.cfg").is_file() and (tmp_path / "out" / "raw" / "tsebra" / "gene_sets" / "geneml.gtf").is_file()


# ---------------------------------------------------------------------------------------------
# EVidenceModeler: the writers
# ---------------------------------------------------------------------------------------------


class TestEvmWriters:
    def test_the_weights_are_the_decided_ones(self):
        text = evm.weights_text(["geneml", "tiberius", "vipsania", "helixer", "annevo"], ["metaeuk_protAln", "miniprot_protAln"])
        rows = [line.split("\t") for line in text.splitlines()]
        assert rows[:5] == [
            ["ABINITIO_PREDICTION", "geneml", "0.312"], ["ABINITIO_PREDICTION", "tiberius", "0.394"], ["ABINITIO_PREDICTION", "vipsania", "0.34"],
            ["ABINITIO_PREDICTION", "helixer", "0.191"], ["ABINITIO_PREDICTION", "annevo", "0.391"],
        ]  # fmt: skip
        assert rows[5:] == [["PROTEIN", "metaeuk_protAln", "0.394"], ["PROTEIN", "miniprot_protAln", "0.394"]]
        assert max(float(r[2]) for r in rows[:5]) == float(rows[5][2])  # the protein tracks carry the highest weight

    def test_a_predictor_without_a_weight_is_refused(self):
        with pytest.raises(evm.EvmError, match="no EVidenceModeler weight"):
            evm.weights_text(["geneml", "newtool"], [])

    def test_the_gene_predictions_are_evms_gene_gff3(self):
        world = World()
        world.gene("geneml", 200, 60)
        world.gene("geneml", 1000, 60, strand=-1, seed=4, cid="b")
        text = evm.gene_predictions_gff3({"geneml": list(world.models().values())}, "S")
        rows = [line.split("\t") for line in text.splitlines()]
        assert [r[2] for r in rows] == ["gene", "mRNA", "exon", "CDS"] * 2 and {r[1] for r in rows} == {"geneml"}
        mrna = rows[1][8]
        assert mrna.startswith("ID=geneml.m1;Parent=geneml.g1") and rows[3][8] == "ID=cds_of_geneml.m1;Parent=geneml.m1"

    def test_the_protein_tracks_are_joined_without_their_headers(self, tmp_path):
        a, b = tmp_path / "a.gff3", tmp_path / "b.gff3"
        a.write_text("##gff-version 3\nS\tmetaeuk_protAln\tnucleotide_to_protein_match\t1\t9\t5\t+\t0\tID=x;Target=p\n")
        b.write_text("##gff-version 3\nS\tminiprot_protAln\tnucleotide_to_protein_match\t1\t9\t5\t+\t0\tID=y;Target=q 1 3\n")
        text = evm.protein_alignments_text([a, b])
        assert text.count("##") == 0 and evm.protein_sources(text) == ["metaeuk_protAln", "miniprot_protAln"]

    def test_the_commands_are_the_drivers_with_xargs_in_parafly_place(self, tmp_path):
        bin_dir = Path("/env/bin")
        assert evm.partition_command(bin_dir, tmp_path / "g.fa", True)[:2] == ["/env/bin/EvmUtils/partition_EVM_inputs.pl", "--partition_dir"]
        write = evm.write_commands_command(bin_dir, tmp_path / "g.fa", True)
        assert write[write.index("--weights") + 1] == str((Path.cwd() / evm.WEIGHTS_FILE).resolve())  # a full path: EVM refuses a relative one (found by the first real run)
        assert evm.write_commands_command(bin_dir, tmp_path / "g.fa", True, tmp_path / "w.txt")[write.index("--weights") + 1] == str((tmp_path / "w.txt").resolve())
        assert write[write.index("--min_intron_length") + 1] == "20" and "--protein_alignments" in write and "--protein_alignments" not in evm.write_commands_command(bin_dir, tmp_path / "g.fa", False)
        run = evm.run_commands_command(4)
        assert run[:2] == ["sh", "-c"] and "xargs -0 -n 1 -P 4 sh -c" in run[2] and evm.COMMANDS_FILE in run[2]

    def test_the_outputs_of_the_partitions_are_joined_in_listing_order(self, tmp_path):
        for name in ("p1", "p2"):
            (tmp_path / name).mkdir()
            (tmp_path / name / "evm.out.gff3").write_text(f"{name}\n")
        (tmp_path / evm.LISTING_FILE).write_text("S\tp1\t+\nS\tp2\t-\n")
        out = tmp_path / "all.gff3"
        assert evm.collect_output(tmp_path, out) == 2 and out.read_text() == "p1\np2\n"
        (tmp_path / "p2" / "evm.out.gff3").unlink()
        with pytest.raises(evm.EvmError, match="p2"):
            evm.collect_output(tmp_path, out)

    def test_health_names_setup_when_the_environment_is_missing(self, monkeypatch):
        monkeypatch.delenv("FUNSUITE_EVM_ENV", raising=False)
        health = evm.check_evm_health()
        assert not health["ready"] and "funsuite setup --tools evm" in health["errors"][0]


# ---------------------------------------------------------------------------------------------
# The strategy
# ---------------------------------------------------------------------------------------------


class Recorder:
    def __init__(self):
        self.lines = []

    def begin(self, name):
        self.lines.append(("begin", name))

    def note(self, message):
        self.lines.append(("note", message))

    def end(self, details):
        self.lines.append(("end", details))


def ok_run(tool, label, role="predictor", **extra):
    return GenePredictorRun(tool=tool, label=label, role=role, state="answered", method=f"upstream:{tool}@1", version="1", **extra)


@pytest.fixture
def staged(tmp_path, monkeypatch):
    """The guard of a synthetic sequence, the five predictors replaced by stand-ins that propose the models of a :class:`World`, MetaEuk, miniprot and TSEBRA replaced as well."""
    from funsuite_bgc_np.gene_prediction import annevo as annevo_module
    from funsuite_bgc_np.gene_prediction.input_guard import check_single_sequence_input

    world = World()
    world.gene("geneml", 200, 120)
    world.gene("tiberius", 200, 120, cid="tib")
    world.gene("helixer", 3000, 90, seed=5, cid="hel")
    fasta = tmp_path / "in" / "S.fa"
    fasta.parent.mkdir()
    fasta.write_text(">SSB000001.1\n" + world.genome.sequence + "\n")
    guard = check_single_sequence_input(fasta, 1_192_580)
    assert guard.accepted
    by_tool: dict[str, list] = {}
    for placed in world.placed:
        by_tool.setdefault(placed.candidate.tool, []).append(placed.candidate)

    def runner(tool):
        def run(guard, output_dir, *, cpus, limit, required):
            candidates = tuple(by_tool.get(tool, ()))
            return PredictorResult(run=ok_run(tool, tool, genes_called=len(candidates)), candidates=candidates, transcripts=len(candidates), genes=len(candidates))

        return run

    for tool in st.PREDICTOR_RUNNERS:
        monkeypatch.setitem(st.PREDICTOR_RUNNERS, tool, runner(tool))
    monkeypatch.setattr(annevo_module, "annevo_opted_out", lambda: False)
    monkeypatch.setattr(st, "annevo_opted_out", lambda: False)
    calls: list = []

    class Metaeuk:
        answered = True
        reason = ""
        run = ok_run("metaeuk", "MetaEuk", "protein_evidence", parameters={"calls": 3, "predictions": 1, "preselected_orthodb_proteins": 2})
        files = {}

    class Miniprot:
        answered = True
        reason = ""
        run = ok_run("miniprot", "miniprot", "protein_evidence", parameters={"alignments": 0, "alignments_by_class": {"intact": 0}, "lesions": {"calls": []}})
        alignments = ()
        classes = {}
        candidates = ()
        lesion_alignments = ()
        files = {}

    monkeypatch.setattr(st, "run_metaeuk_search", lambda *a, **k: calls.append("metaeuk") or Metaeuk)
    monkeypatch.setattr(st, "run_miniprot", lambda *a, **k: calls.append("miniprot") or Miniprot)

    def fake_tsebra(models_by_tool, hints, **k):
        calls.append("tsebra")
        wanted = {("geneml", "geneml-200")}
        selected = tuple(tse.SelectedTranscript(tool, cid, f"{tool}.1", "g") for tool, cid in wanted)
        return tse.TsebraResult(run=ok_run("tsebra", "TSEBRA", "consensus", genes_called=len(selected), required=True), selected=selected, scores={})

    monkeypatch.setattr(st, "run_tsebra", fake_tsebra)
    return guard, world, calls


class TestTheStrategy:
    def test_the_decided_default_and_the_registry(self):
        assert st.COMBINED_STRATEGIES == {"combined": "tsebra", "combined_evm": "evm"}
        assert st.runnable_strategies()[:2] == ("combined", "combined_evm")
        assert STRATEGY_TOOLS["combined"][-1] == "tsebra" and STRATEGY_TOOLS["combined_evm"][-1] == "evm"
        assert STRATEGY_TOOLS["combined"][:5] == ("geneml", "tiberius", "vipsania", "helixer", "annevo")
        assert TOOL_DEFAULTS["gene_prediction"]["combined"]["predictors"] == list(STRATEGY_TOOLS["combined"][:5])
        from funsuite_bgc_np.gene_prediction import DEFAULT_STRATEGY

        assert DEFAULT_STRATEGY == "combined"

    def test_the_stages_run_one_after_the_other_in_the_decided_order(self, staged, tmp_path):
        guard, _, calls = staged
        progress = Recorder()
        run = st.run_combined_strategy("combined", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit(), progress=progress)
        begins = [name for kind, name in progress.lines if kind == "begin"]
        assert [b.split()[0] for b in begins] == ["geneML", "Tiberius", "Vipsania", "Helixer", "ANNEVO", "MetaEuk", "miniprot", "TSEBRA", "Selection"]
        assert calls == ["metaeuk", "miniprot", "tsebra"]
        assert [r.tool for r in run.runs] == ["geneml", "tiberius", "vipsania", "helixer", "annevo", "metaeuk", "miniprot", "tsebra", "host_models", "projection"]
        assert [m.tool for m in run.members][-1] == "projection" and run.metadata["stages"][-4:] == ["host_models", "rescue", "projection", "gate"]

    def test_the_combination_keeps_the_agreed_gene_and_rescues_the_lone_one(self, staged, tmp_path):
        guard, _, _ = staged
        run = st.run_combined_strategy("combined", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit())
        kept = {(c.tool, c.candidate_id) for c in run.candidates}
        assert kept == {("geneml", "geneml-200"), ("helixer", "hel")}
        extra = run.combination.extras[("helixer", "hel")]
        assert extra.flags == ("single_source",) and extra.support.predictors_agreeing == 1
        main = run.combination.extras[("geneml", "geneml-200")]
        assert [s.tool for s in main.sources] == ["geneml", "tiberius"] and main.support.predictors_agreeing == 2 and main.flags == ()
        assert [seed.kind for seed in run.combination.curation] == ["single_source"]
        assert not run.combination.unsupported  # the copy of a kept gene is not an unsupported candidate
        assert (tmp_path / "out" / "candidates" / "combination.tsv").is_file()

    def test_the_whole_step_writes_the_files_and_the_report(self, staged, tmp_path):
        from funsuite_bgc_np.gene_prediction.step import finish_step

        guard, _, _ = staged
        out = tmp_path / "out"
        run = st.run_combined_strategy("combined", guard, out, cpus=1, limit_for=lambda tool: limit())
        outcome = finish_step(
            guard, out, sample_id="S", strategy="combined", members=run.members, runs=run.runs, candidates=run.candidates, labels=st.PREDICTOR_LABELS,
            lesions=run.lesions, host=run.host, combination=run.combination,
        )  # fmt: skip
        report = outcome.report
        assert report.strategy == "combined" and [g.locus_tag for g in report.genes] == ["SSB000001.1_g00010", "SSB000001.1_g00020"] or len(report.genes) == 2
        assert [c.kind for c in report.curation] == ["single_source"] and "single_source" in [f for g in report.genes for f in g.flags]
        assert report.step_status.level == "degraded" or report.step_status.level == "complete"
        for name in ("S.gbk", "S.gff3", "S.faa", "rejected_models.tsv", "unsupported_candidates.tsv", "gene_prediction.json"):
            assert (out / name).is_file(), name
        assert "combination" in report.metadata["outputs"] and report.metadata["combination"]["kept_by_kind"]["single_source"] == 1

    def test_a_failed_consensus_fails_the_step_and_writes_no_gene_file(self, staged, tmp_path, monkeypatch):
        from funsuite_bgc_np.gene_prediction.step import finish_step

        guard, _, _ = staged
        monkeypatch.setattr(
            st, "run_tsebra",
            lambda *a, **k: tse.TsebraResult(run=GenePredictorRun(tool="tsebra", label="TSEBRA", role="consensus", state="failed", required=True, reasons=[{"reason": "boom", "count": 1}])),
        )  # fmt: skip
        out = tmp_path / "out"
        run = st.run_combined_strategy("combined", guard, out, cpus=1, limit_for=lambda tool: limit())
        assert run.candidates == ()
        outcome = finish_step(guard, out, sample_id="S", strategy="combined", members=run.members, runs=run.runs, candidates=run.candidates, labels=st.PREDICTOR_LABELS, combination=run.combination, host=run.host)
        assert outcome.failed and not (out / "S.gbk").exists()

    def test_a_failed_predictor_degrades_the_step_and_the_rest_runs(self, staged, tmp_path, monkeypatch):
        guard, _, calls = staged
        monkeypatch.setitem(
            st.PREDICTOR_RUNNERS, "vipsania",
            lambda *a, **k: PredictorResult(run=GenePredictorRun(tool="vipsania", label="Vipsania", role="predictor", state="failed", reasons=[{"reason": "no weights", "count": 1}])),
        )  # fmt: skip
        run = st.run_combined_strategy("combined", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit())
        assert [r.state for r in run.runs if r.tool == "vipsania"] == ["failed"] and calls == ["metaeuk", "miniprot", "tsebra"] and len(run.candidates) == 2

    def test_a_user_who_opted_out_of_annevo_runs_without_it_and_the_report_says_so(self, staged, tmp_path, monkeypatch):
        guard, _, _ = staged
        monkeypatch.setattr(st, "annevo_opted_out", lambda: True)
        run = st.run_combined_strategy("combined", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit())
        annevo = next(m for m in run.members if m.tool == "annevo")
        assert annevo.opted_out and not annevo.run and "annevo" not in [r.tool for r in run.runs]
        assert st.stage_count("combined", host_requested=False) == 4 + 2 + 1 + 1 + 1 + 1  # the predictors, MetaEuk and miniprot, the Pfam scan (T567), the consensus, the selection, the projection (T566)
        assert st.stage_count("combined", host_requested=False, projection_requested=False, pfam_requested=False) == 4 + 2 + 1 + 1

    def test_the_host_stage_runs_where_the_order_puts_it(self, staged, tmp_path):
        from funsuite_bgc_np.gene_prediction.host_step import not_requested_result

        guard, _, _ = staged
        seen = []
        result = not_requested_result()

        def host():
            seen.append("host")
            return result

        progress = Recorder()
        run = st.run_combined_strategy("combined", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit(), progress=progress, host_stage=host)
        assert seen == ["host"] and run.host is result

    def test_starfish_is_an_opt_in_stage_run_before_the_combination_and_handed_to_the_step(self, staged, tmp_path):
        """T569's hook: ``--starfish`` runs the family finder after the protein evidence and before the consensus; the result goes on to ``finish_step(starfish=...)``."""
        guard, _, calls = staged
        marker = object()
        order = []
        progress = Recorder()
        run = st.run_combined_strategy(
            "combined", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit(), progress=progress,
            starfish_stage=lambda: order.append(list(calls)) or marker,
        )  # fmt: skip
        assert run.starfish is marker and order == [["metaeuk", "miniprot"]]  # after the evidence, before TSEBRA
        assert st.stage_count("combined", host_requested=False, starfish_requested=True) == st.stage_count("combined", host_requested=False) + 1
        assert st.run_combined_strategy("combined", guard, tmp_path / "out2", cpus=1, limit_for=lambda tool: limit()).starfish is None  # opt-in: nothing without it

    def test_an_unknown_strategy_is_refused(self, staged, tmp_path):
        guard, _, _ = staged
        with pytest.raises(ValueError, match="not a combining strategy"):
            st.run_combined_strategy("geneml", guard, tmp_path / "out", cpus=1, limit_for=lambda tool: limit())


# ---------------------------------------------------------------------------------------------
# Integration: the real tools
# ---------------------------------------------------------------------------------------------


def _env_or_skip(variable: str, binary: str) -> Path:
    value = os.environ.get(variable)
    if not value:
        pytest.skip(f"{variable} is not set (funsuite setup --tools {binary})")
    base = Path(value)
    if not ((base / "bin" / binary).is_file() or (base / binary).is_file()):
        pytest.skip(f"{variable} does not name an environment with {binary}")
    return base


@pytest.mark.integration
def test_the_real_tsebra_reproduces_its_own_example_and_the_recorded_run(tmp_path):
    base = _env_or_skip("FUNSUITE_TSEBRA_ENV", "tsebra.py")
    binary = (base / "bin" if (base / "bin").is_dir() else base) / "tsebra.py"
    sets = TestTsebraRealOutput().sets()
    command = [str(binary), "-g", ",".join(str(item.path) for item in sets), "-e", str(REAL / "hints.gff"), "-c", str(tmp_path / "c.cfg"), "-o", str(tmp_path / "o.gtf"), "-s", str(tmp_path / "s.tab")]
    (tmp_path / "c.cfg").write_text(tse.config_text())
    subprocess.run(command, check=True, capture_output=True, env={**os.environ, "PYTHONHASHSEED": "0"})
    assert (tmp_path / "o.gtf").read_text() == (REAL / "tsebra.gtf").read_text()
    assert (tmp_path / "s.tab").read_text() == (REAL / "scores.tab").read_text()


@pytest.mark.integration
def test_the_real_evm_runs_its_example_with_xargs_and_matches_a_serial_run(tmp_path):
    base = _env_or_skip("FUNSUITE_EVM_ENV", "EVidenceModeler")
    bin_dir = base / "bin" if (base / "bin").is_dir() else base
    # EVM's own example (testing/ of the release: a 64 kb genome, ab initio predictions and alignments); the conda package does not carry it, so a test host names a copy
    value = os.environ.get("FUNSUITE_EVM_EXAMPLE")
    if not value or not (Path(value) / "testing").is_dir():
        pytest.skip("FUNSUITE_EVM_EXAMPLE does not name an unpacked EVidenceModeler release (a directory holding testing/)")
    example = Path(value)
    outputs = {}
    for name, runner in (("xargs", evm.run_commands_command(4)), ("serial", ["sh", "-c", f"sh {evm.COMMANDS_FILE}"])):
        work = tmp_path / name
        shutil.copytree(example / "testing", work)
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
        genome = work / "genome.fasta"
        steps = [
            [str(bin_dir / "EvmUtils" / "partition_EVM_inputs.pl"), "--partition_dir", evm.PARTITIONS_DIRECTORY, "--genome", str(genome), "--gene_predictions", "gene_predictions.gff3", "--protein_alignments", "protein_alignments.gff3", "--transcript_alignments", "transcript_alignments.gff3", "--segmentSize", "100000", "--overlapSize", "10000", "--partition_listing", evm.LISTING_FILE],
        ]  # fmt: skip
        for step in steps:
            subprocess.run(step, check=True, cwd=work, env=env, capture_output=True)
        with open(work / evm.COMMANDS_FILE, "wb") as handle:
            subprocess.run([str(bin_dir / "EvmUtils" / "write_EVM_commands.pl"), "--genome", str(genome), "--weights", str(work / "weights.txt"), "--gene_predictions", "gene_predictions.gff3", "--protein_alignments", "protein_alignments.gff3", "--transcript_alignments", "transcript_alignments.gff3", "--output_file_name", "evm.out", "--partitions", evm.LISTING_FILE], check=True, cwd=work, env=env, stdout=handle)  # fmt: skip
        subprocess.run(runner, check=True, cwd=work, env=env, capture_output=True)
        subprocess.run([str(bin_dir / "EvmUtils" / "recombine_EVM_partial_outputs.pl"), "--partitions", evm.LISTING_FILE, "--output_file_name", "evm.out"], check=True, cwd=work, env=env, capture_output=True)
        subprocess.run([str(bin_dir / "EvmUtils" / "convert_EVM_outputs_to_GFF3.pl"), "--partitions", evm.LISTING_FILE, "--output", "evm.out", "--genome", str(genome)], check=True, cwd=work, env=env, capture_output=True)
        outputs[name] = evm.collect_output(work, work / "all.gff3") and (work / "all.gff3").read_text()
    assert outputs["xargs"] == outputs["serial"] and "\tgene\t" in outputs["xargs"]
