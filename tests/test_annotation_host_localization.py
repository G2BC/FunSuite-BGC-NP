"""BGC Annotate: the ``host_localization`` annotator, LOCALIZER host-gated and capped at E4 (T831; ``docs/bgc_annotate.md`` §32.15).

The annotator runs LOCALIZER as its own process (``python Scripts/LOCALIZER.py -e -M -i <fasta> -o <folder>``, with WEKA 3.6.12,
``pepstats`` and ``perl`` behind it) on the proteins ``localization`` recorded a signal peptide of SignalP 6 or of TargetP 2.0 for,
cutting each at that cleavage site, and reads upstream's own ``Results.txt``. The unit tier runs a **stand-in ``LOCALIZER.py``** (a few lines of python that
writes a table in the exact format of upstream's, with calls chosen by each sequence's length, and records what environment it was
started in) through the real wrapper (:func:`funsuite_bgc_np.localizer.run_localizer`: the real process, environment, arguments and
parser) and the real runner; the real program is the integration test at the end (it needs ``funsuite setup --tools localizer``).

The recorded oracle of the parser is ``tests/fixtures/annotation/localizer/effector_testing_results.txt``, the unedited table the
real tool wrote for the four proteins of its own test set, whose ``ToxA`` line is the one upstream's README documents.
"""

from __future__ import annotations

import csv
import json
import os
import random
import stat
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import host_context as hc
from funsuite_bgc_np import localizer as lz
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key, vocabulary
from funsuite_bgc_np.bgc_annotate import ANNOTATORS, annotator_tools, default_annotator_names, load_scope, run_bgc_annotate
from funsuite_bgc_np.bgc_annotate import host_localization as annotator
from funsuite_bgc_np.bgc_annotate import host_localization_block as hlb
from funsuite_bgc_np.bgc_annotate.annotator import AnnotatorContext, ProteinInput, tools_left_out_for_host
from funsuite_bgc_np.bgc_annotate.host_localization import ANNOTATOR, HostLocalization
from funsuite_bgc_np.consolidation.models import (
    HOST_LOCALIZATION_GENE_EXPORT_FIELDS,
    AnnotationEvidence,
    BgcAnnotateReport,
    host_localization_export_facts,
    host_localization_text,
    host_localization_window_text,
)
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import TimeLimit
from funsuite_bgc_np.setup_envs import TOOL_ENVS
from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL, required_tools_for_step

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src" / "funsuite_bgc_np"
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "localizer" / "effector_testing_results.txt"
SAMPLE = "SYN_001"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


#: Six synthetic proteins of 60 to 65 residues in two BGCs; the stand-in's calls are chosen by ``len(sequence) % 4``.
GENES = [f"SYN_{i:03d}" for i in range(1, 7)]
BGCS = {"BGC_A": GENES[:3], "BGC_B": GENES[3:]}
#: The feature id of the whole signal peptide in each tool's rows, as ``localization`` writes them.
SIGNALP_ID = "SignalP:SignalP-Sec-SPI"
SIGNAL_PEPTIDE_IDS = {"SignalP": SIGNALP_ID, "TargetP": "TargetP:SP", "Phobius": "Phobius:SIGNAL_PEPTIDE", "DeepTMHMM2": "DeepTMHMM2:SIGNAL_PEPTIDE"}
#: The signal-peptide rows of one real protein, cut down to the fields the scope reads: a 142-residue hypothetical protein of the curated
#: Starship CCHY01_s00026 (BGC Annotate run of 2026-12-04, ``evidence/localization.tsv``). Phobius alone called a signal peptide; SignalP 6,
#: TargetP 2.0 and DeepTMHMM2 called none, so the gene's secretion class is ``not_secreted``.
PHOBIUS_ONLY = [
    {"feature_type": "signal_peptide", "feature_id": "Phobius:SIGNAL_PEPTIDE", "q_start": 1, "q_end": 41, "tool": "Phobius", "method": "upstream:phobius@1.01"},
    {"feature_type": "signal_peptide", "feature_id": "Phobius:SIGNAL_PEPTIDE_C_REGION", "q_start": 34, "q_end": 41, "tool": "Phobius", "method": "upstream:phobius@1.01"},
    {"feature_type": "signal_peptide", "feature_id": "Phobius:SIGNAL_PEPTIDE_H_REGION", "q_start": 14, "q_end": 33, "tool": "Phobius", "method": "upstream:phobius@1.01"},
    {"feature_type": "signal_peptide", "feature_id": "Phobius:SIGNAL_PEPTIDE_N_REGION", "q_start": 1, "q_end": 13, "tool": "Phobius", "method": "upstream:phobius@1.01"},
]
#: The signal peptide each gene's protein is cut at in the tests that supply ``localization``'s rows; ``None``: no row, so not asked.
SIGNAL_PEPTIDE_END = {GENES[0]: 20, GENES[1]: 18, GENES[2]: 22, GENES[3]: 20, GENES[4]: None, GENES[5]: 20}


def _protein(number: int) -> str:
    rng = random.Random(831_000 + number)
    return "M" + "".join(rng.choices("ACDEFGHIKLMNPQRSTVWY", k=59 + number))


PROTEINS = {tag: _protein(number) for number, tag in enumerate(GENES)}
KEYS = {tag: sequence_key(sequence) for tag, sequence in PROTEINS.items()}

#: What the stand-in prints for ``len(mature) % 4``: the three columns of upstream's table, in its own format.
STAND_IN_ROWS = {
    0: ("Y (0.93 | 5-40)", "-", "-"),
    1: ("-", "Y (0.71 | 3-25)", "-"),
    2: ("-", "-", "Y (KRKR)"),
    3: ("-", "-", "-"),
}

STAND_IN = f'''#!/usr/bin/env python3
"""Stand-in for upstream's Scripts/LOCALIZER.py: same command line, same Results.txt, calls chosen by each sequence's length.

It reproduces the two things about upstream's format a hand-written sample gets wrong: the identifier column is padded to the
longest identifier (at least len("Identifier")) and each of the first two call columns is padded to 18 characters. It records the
environment it was started in, so the tests can assert the contract of localizer.localizer_environment().
"""
import getopt, json, os, sys, tempfile
ROWS = {json.dumps(STAND_IN_ROWS)}
opts, _ = getopt.getopt(sys.argv[1:], "peMhS:o:i:")
options = dict(opts)
ids, seqs = [], []
for line in open(options["-i"]):
    line = line.rstrip("\\n")
    if line.startswith(">"):
        ids.append(line[1:].strip()); seqs.append("")
    else:
        seqs[-1] += line.strip()
run_dir = tempfile.mkdtemp()  # upstream does this too: TMPDIR must be the scratch directory
with open(os.path.join(os.getcwd(), "stand_in_seen.json"), "w") as seen:
    json.dump({{"argv": sys.argv[1:], "cwd": os.getcwd(), "tmp": run_dir, "path": os.environ["PATH"].split(os.pathsep)[:3],
               "java_home": os.environ.get("JAVA_HOME"), "pythonpath": os.environ.get("PYTHONPATH"),
               "java_tool_options": os.environ.get("JAVA_TOOL_OPTIONS"), "nobytecode": os.environ.get("PYTHONDONTWRITEBYTECODE"),
               "script_dir": sys.path[0], "lengths": [len(s) for s in seqs]}}, seen)
padding = max([len(i) for i in ids] + [len("Identifier")])
lines = ["# -----------------", "# LOCALIZER 1.0.5 Predictions (-e mode) ", "# -----------------"]
lines.append("Identifier".ljust(padding) + "\\t" + "Chloroplast".ljust(18) + "\\t" + "Mitochondria".ljust(18) + "\\t" + "Nucleus")
for ident, seq in zip(ids, seqs):
    chloro, mito, nucleus = ROWS[str(len(seq) % 4)]
    lines.append(ident.ljust(padding) + "\\t" + chloro.ljust(18) + "\\t" + mito.ljust(18) + "\\t" + nucleus)
os.makedirs(options["-o"], exist_ok=True)
open(os.path.join(options["-o"], "Results.txt"), "w").write("\\n".join(lines) + "\\n")
print("Over 10% are done...")  # upstream prints progress on stdout, where its table also goes: the run must read Results.txt
'''


class LocalizerCounter:
    """How many LOCALIZER processes the runner started."""

    processes = 0


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An asset root holding the stand-in ``LOCALIZER.py`` and a helper environment whose python is this interpreter.

    ``java``, ``perl`` and ``pepstats`` are stand-ins that print the pinned versions, so the pre-flight can be exercised without
    the real environment; the stand-in script starts none of them.
    """
    root = tmp_path / "assets"
    (root / "Scripts").mkdir(parents=True)
    (root / lz.SCRIPT).write_text(STAND_IN, encoding="utf-8")
    env = tmp_path / "funsuite-localizer"
    (env / "bin").mkdir(parents=True)
    (env / "bin" / "python").symlink_to(sys.executable)
    java = env / "lib" / "jvm" / "bin" / "java"
    java.parent.mkdir(parents=True)
    java.write_text('#!/bin/sh\necho \'openjdk version "17.0.21" 2026-11-17 LTS\' >&2\n', encoding="utf-8")
    for program, text in (
        ("perl", "#!/bin/sh\necho \"version='5.44.0';\"\n"),
        ("pepstats", '#!/bin/sh\necho "Report EMBOSS:6.6.0.0"\n'),
    ):
        path = env / "bin" / program
        path.write_text(text, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
    java.chmod(java.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("FUNSUITE_LOCALIZER_DIR", str(root))
    monkeypatch.setenv("FUNSUITE_LOCALIZER_ENV", str(env))
    monkeypatch.setattr(lz, "missing_localizer_assets", lambda root=None, deep=False: [])
    monkeypatch.setattr(lz, "localizer_asset_problems", lambda root=None, deep=False: {key: [] for key in lz.LOCALIZER_ASSET_KEYS})
    LocalizerCounter.processes = 0
    original = lz.run_localizer

    def counting(*args: Any, **kwargs: Any):
        LocalizerCounter.processes += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(lz, "run_localizer", counting)
    return root


def _tree(root: Path) -> Path:
    """A BGC Mining report and GenBank of the synthetic sample (synthetic coordinates; the annotator reads the proteins)."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    where = {tag: (100 * n + 1, 100 * n + 30) for n, tag in enumerate(GENES)}
    features = [
        SeqFeature(FeatureLocation(start - 1, end, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [PROTEINS[tag]]})
        for tag, (start, end) in where.items()
    ]
    record = SeqRecord(Seq("N" * 700), id=SAMPLE, name=SAMPLE, description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-11-27T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": bgc_id,
                "scaffold": SAMPLE,
                "consensus_class": "NRPS",
                "consensus_tier": "Low",
                "max_start": min(where[tag][0] for tag in members),
                "max_end": max(where[tag][1] for tag in members),
                "genes": [{"locus_tag": tag, "start": where[tag][0], "end": where[tag][1], "strand": 1} for tag in members],
                "tool_predictions": [{"tool_name": "FunBGCeX", "original_id": "BGC1", "raw_class": "NRPS", "start": 1, "end": 2}],
                "mobilome": {},
            }
            for bgc_id, members in BGCS.items()
        ],
        "metadata": {"tool_runs": {}},
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


def _signal_rows(ends: dict[str, int | None] | None = None) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """``AnnotatorContext.rows`` as the runner builds it for ``reads_rows = ("localization",)``: a ``signal_peptide`` row per gene that has one.

    The shape is the one the runner hands over (``ROW_FIELDS`` only), with ``q_start`` 1 and ``q_end`` the cleavage position, as
    both SignalP (through the InterProScan run) and TargetP write it.
    """
    ends = SIGNAL_PEPTIDE_END if ends is None else ends
    rows: dict[str, list[dict[str, Any]]] = {}
    for tag, end in ends.items():
        if end is None:
            rows[KEYS[tag]] = []
            continue
        rows[KEYS[tag]] = [
            {"feature_type": "signal_peptide", "feature_id": SIGNALP_ID, "q_start": 1, "q_end": end, "tool": "SignalP", "method": "upstream:signalp@6.0", "qualifiers": {}}
        ]
    return {"localization": rows}


def _sp(tool: str, end: int | None) -> dict[str, Any]:
    """One ``signal_peptide`` row as ``localization`` writes it for ``tool`` (``end`` ``None``: a call with no cleavage site)."""
    return {"feature_type": "signal_peptide", "feature_id": SIGNAL_PEPTIDE_IDS[tool], "q_start": None if end is None else 1, "q_end": end, "tool": tool, "method": f"upstream:{tool.lower()}"}


def _context(sample: Path, host: str = "plant", *, rows: dict[str, Any] | None = None, limit: TimeLimit | None = None) -> AnnotatorContext:
    """A context carrying the scope's proteins and ``localization``'s rows, for the tests that drive the annotator directly."""
    proteins = {KEYS[tag]: ProteinInput(seq_key=KEYS[tag], translation=PROTEINS[tag], locus_tags=(tag,)) for tag in GENES}
    return AnnotatorContext(
        sample_id=SAMPLE,
        sample_dir=sample,
        consolidated_report=sample / step_reports.BGC_MINING_REPORT,
        cpus=1,
        limit=limit or fresh_limit(),
        log=lambda _message: None,
        proteins=proteins,
        rows=_signal_rows() if rows is None else rows,
        options={hc.HOST_CONTEXT_OPTION: host},
    )


def _run(sample: Path, host: str = "plant") -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [HostLocalization()], cpus=2, host_context=host)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


def _evidence(tag: str, **fields: Any) -> AnnotationEvidence:
    return AnnotationEvidence.create(annotator=ANNOTATOR, seq_key=KEYS[tag], locus_tag=tag, bgc_ids=["BGC_A"], **fields)


def _signal(end: int = 20) -> annotator.SignalPeptide:
    return annotator.SignalPeptide(end, "SignalP", "upstream:signalp@6.0", SIGNALP_ID)


# --------------------------------------------------------------------------------------------------------------------
# Upstream's own table: the parser, against the recorded real output


class TestTheTable:
    def test_the_real_table_of_the_test_set_parses_to_the_calls_the_authors_document(self):
        """The oracle is upstream's own output; its ToxA line is the one its README documents."""
        results = lz.parse_table(FIXTURE.read_text(encoding="utf-8"))
        assert [item.identifier for item in results] == ["CRN15", "Ecp2", "AVR-Pii", "ToxA"]
        assert [item.compartments for item in results] == [("nucleus",), (), (), ("chloroplast",)]
        (nucleus,) = [c for c in results[0].calls]
        assert (nucleus.compartment, nucleus.motifs, nucleus.probability) == ("nucleus", ("KRKR",), None)
        (chloroplast,) = [c for c in results[3].calls]
        assert (chloroplast.probability, chloroplast.start, chloroplast.end) == (0.877, 62, 130)

    def test_a_protein_with_no_call_is_a_line_with_no_call_not_a_missing_line(self):
        results = lz.parse_table(FIXTURE.read_text(encoding="utf-8"))
        assert results[1].calls == () and results[1].call(lz.CHLOROPLAST) is None

    def test_the_identifier_column_is_read_stripped_because_upstream_pads_it(self):
        text = "Identifier        \tChloroplast       \tMitochondria      \tNucleus\nLONG_IDENTIFIER  \t-                 \t-                 \t-\n"
        assert [item.identifier for item in lz.parse_table(text)] == ["LONG_IDENTIFIER"]

    @pytest.mark.parametrize(
        "cells",
        [
            ("Y (0.9)", "-", "-"),  # a transit peptide with no window
            ("-", "-", "Y (0.5 | 1-9)"),  # a probability in the nucleus column, which upstream never prints
            ("Y (1.5 | 1-9)", "-", "-"),  # a probability outside 0 to 1
            ("Y (0.9 | 9-1)", "-", "-"),  # a window that ends before it starts
            ("maybe", "-", "-"),
        ],
    )
    def test_a_cell_upstream_would_never_write_is_refused_never_guessed(self, cells: tuple[str, str, str]):
        header = "Identifier\tChloroplast\tMitochondria\tNucleus\n"
        with pytest.raises(lz.LocalizerError):
            lz.parse_table(header + "G1\t" + "\t".join(cells) + "\n")

    def test_another_header_is_refused(self):
        with pytest.raises(lz.LocalizerError, match="expected columns"):
            lz.parse_table("Identifier\tChloroplast\tNucleus\nG1\t-\t-\n")

    def test_an_empty_table_is_refused(self):
        with pytest.raises(lz.LocalizerError, match="empty table"):
            lz.parse_table("# only a comment\n")


# --------------------------------------------------------------------------------------------------------------------
# What a protein may be asked about: the ambiguous-residue refusal


class TestWhatMayBeAsked:
    def test_a_protein_with_an_ambiguous_residue_is_refused_because_upstream_randomises_it(self):
        """Measured 2026-11-27: three runs of one protein with 20 X residues gave two different windows and no call."""
        reason = lz.assessable("MKVX" + "A" * 50)
        assert reason is not None and "random" in reason and "X" in reason

    @pytest.mark.parametrize("residue", sorted(lz.AMBIGUOUS_RESIDUES))
    def test_every_residue_upstream_replaces_at_random_is_refused(self, residue: str):
        assert lz.assessable("MKV" + residue) is not None

    def test_an_ordinary_protein_is_assessable(self):
        assert lz.assessable(PROTEINS[GENES[0]]) is None

    def test_an_empty_sequence_is_refused(self):
        assert lz.assessable("   ") is not None

    def test_the_wrapper_refuses_to_write_such_a_protein_into_its_fasta(self, tmp_path: Path):
        with pytest.raises(lz.LocalizerError, match="cannot be given to LOCALIZER"):
            lz.write_fasta([("G1", "MKVX")], tmp_path / "in.faa")

    def test_an_identifier_with_a_space_is_refused_because_the_table_is_tab_separated(self, tmp_path: Path):
        with pytest.raises(lz.LocalizerError, match="one word"):
            lz.write_fasta([("G 1", "MKV")], tmp_path / "in.faa")


# --------------------------------------------------------------------------------------------------------------------
# The scope: a protein with a signal peptide of SignalP 6 or of TargetP 2.0, cut at its cleavage site


class TestTheScope:
    def test_the_rows_that_count_are_the_ones_the_secretion_class_is_made_from(self):
        """SignalP 6's Sec/SPI row, then TargetP 2.0's SP row: the ``secretion`` section of the policies, which reconciliation applies."""
        sources = annotator.signal_peptide_sources()
        assert sources == {"SignalP": frozenset({SIGNALP_ID}), "TargetP": frozenset({"TargetP:SP"})}
        assert list(sources) == ["SignalP", "TargetP"], "SignalP is the tool the class reads first"
        secretion = yaml.safe_load((SRC / "resources" / "annotation_policies.yaml").read_text(encoding="utf-8"))["secretion"]
        assert sources["SignalP"] == frozenset(secretion["signal_peptide"]["feature_ids"])
        assert sources["TargetP"] == frozenset(secretion["targetp"]["signal_peptide"]["feature_ids"])

    def test_the_cleavage_site_is_the_greatest_end_of_the_rows_that_count(self):
        found = annotator.signal_peptide_of([_sp("SignalP", 30), _sp("TargetP", 31)])
        assert found is not None and (found.end, found.tool, found.feature_id) == (31, "TargetP", "TargetP:SP")

    def test_where_the_two_tools_end_at_the_same_residue_the_site_is_signalps_whatever_the_order_of_the_rows(self):
        for rows in ([_sp("SignalP", 19), _sp("TargetP", 19)], [_sp("TargetP", 19), _sp("SignalP", 19)]):
            found = annotator.signal_peptide_of(rows)
            assert found is not None and (found.end, found.tool) == (19, "SignalP")

    def test_a_signal_peptide_only_phobius_recorded_does_not_open_the_scope(self):
        """The real rows of a protein whose secretion class is ``not_secreted``: a transit peptide called on it contradicts that class."""
        assert annotator.signal_peptide_of(PHOBIUS_ONLY) is None
        reason = annotator.not_asked_reason(PHOBIUS_ONLY)
        assert "only by Phobius," in reason and "SignalP or TargetP" in reason and "secretion class" in reason

    def test_the_reason_names_every_tool_whose_signal_peptide_does_not_count(self):
        assert "only by DeepTMHMM2 and Phobius," in annotator.not_asked_reason([_sp("Phobius", 25), _sp("DeepTMHMM2", 27)])

    def test_the_later_end_of_a_tool_that_does_not_count_does_not_move_the_cut(self):
        found = annotator.signal_peptide_of([_sp("DeepTMHMM2", 30), _sp("Phobius", 33), _sp("SignalP", 27), _sp("TargetP", 17)])
        assert found is not None and (found.end, found.tool) == (27, "SignalP")

    def test_a_row_of_another_feature_type_is_not_a_signal_peptide(self):
        assert annotator.signal_peptide_of([{"feature_type": "tm_topology", "feature_id": SIGNALP_ID, "tool": "SignalP", "q_end": 30}]) is None

    def test_a_signal_peptide_row_with_no_position_gives_no_cut_so_the_protein_is_not_asked_about(self):
        """TargetP calls some proteins SP and gives no cleavage site: never cut at a guess, and never at the site of a tool that does not count."""
        rows = [_sp("TargetP", None), _sp("Phobius", 22)]
        assert annotator.signal_peptide_of(rows) is None
        assert annotator.not_asked_reason(rows).startswith("TargetP recorded a signal peptide with no cleavage site")

    def test_a_protein_with_a_phobius_only_signal_peptide_is_skipped_and_its_row_says_why(self, tmp_path: Path):
        proteins = _context(_tree(tmp_path)).proteins
        key = KEYS[GENES[0]]
        rows = _signal_rows()
        rows["localization"][key] = PHOBIUS_ONLY
        chosen = annotator.scope_of(proteins, rows)
        signal, reason = chosen[key]
        assert signal is None and reason == annotator.not_asked_reason(PHOBIUS_ONLY)
        assert annotator.digests_of(chosen)[key] == "skip", "a protein asked about under the earlier rule is not served from the cache"
        assert key not in dict(annotator.mature_proteins(proteins, chosen)), "LOCALIZER is not given its sequence"
        (row,) = annotator.rows_from_results([], {key: chosen[key]}, "plant")[key]
        assert row["feature_id"] == hlb.NOT_ASSESSED and row["tool"] == "funsuite"
        assert row["qualifiers"]["not_assessed_reason"] == reason and row["qualifiers"]["signal_peptide"] is None

    def test_a_protein_with_no_signal_peptide_row_is_not_asked_about(self, tmp_path: Path):
        chosen = annotator.scope_of(_context(_tree(tmp_path)).proteins, _signal_rows())
        _signal, reason = chosen[KEYS[GENES[4]]]
        assert reason is not None and "no signal peptide is recorded" in reason

    def test_a_protein_with_one_is_asked_about_and_cut_at_it(self, tmp_path: Path):
        proteins = _context(_tree(tmp_path)).proteins
        chosen = annotator.scope_of(proteins, _signal_rows())
        signal, reason = chosen[KEYS[GENES[0]]]
        assert reason is None and signal is not None and signal.end == 20
        (pair,) = [p for p in annotator.mature_proteins(proteins, chosen) if p[0] == KEYS[GENES[0]]]
        assert pair[1] == PROTEINS[GENES[0]][20:]

    def test_without_localizations_rows_nothing_is_asked_about_and_the_reason_says_so(self, tmp_path: Path):
        """Undefined is not negative: the annotator cannot know which protein is secreted, so it refuses all of them."""
        chosen = annotator.scope_of(_context(_tree(tmp_path)).proteins, {})
        assert {reason for _signal, reason in chosen.values()} == {
            "the localization annotator did not run in this step run, so no signal peptide is recorded"
        }

    def test_a_mature_sequence_with_an_ambiguous_residue_is_refused_with_its_reason(self, tmp_path: Path):
        proteins = {KEYS[GENES[0]]: ProteinInput(seq_key=KEYS[GENES[0]], translation="M" * 20 + "AXA" * 10, locus_tags=(GENES[0],))}
        chosen = annotator.scope_of(proteins, _signal_rows({GENES[0]: 20}))
        _signal, reason = chosen[KEYS[GENES[0]]]
        assert reason is not None and "mature sequence cannot be given to LOCALIZER" in reason

    def test_the_digest_is_the_cut_site_so_a_moved_cleavage_site_is_asked_again(self, tmp_path: Path):
        proteins = _context(_tree(tmp_path)).proteins
        first = annotator.digests_of(annotator.scope_of(proteins, _signal_rows({tag: 20 for tag in GENES})))
        moved = annotator.digests_of(annotator.scope_of(proteins, _signal_rows({**{tag: 20 for tag in GENES}, GENES[0]: 25})))
        assert first[KEYS[GENES[0]]] == "mature:20" and moved[KEYS[GENES[0]]] == "mature:25"
        assert first[KEYS[GENES[1]]] == moved[KEYS[GENES[1]]], "a protein whose cut did not move keeps its digest"

    def test_a_protein_not_asked_about_has_the_skip_digest(self, tmp_path: Path):
        digests = annotator.digests_of(annotator.scope_of(_context(_tree(tmp_path)).proteins, _signal_rows()))
        assert digests[KEYS[GENES[4]]] == "skip"

    def test_the_scope_is_not_in_the_cache_key(self):
        """A protein searched under one scope is served under another; which protein is asked about is its digest."""
        assert "scope" not in json.dumps(annotator.run_parameters(None))
        assert "signal" not in json.dumps(annotator.run_parameters(None))


# --------------------------------------------------------------------------------------------------------------------
# The run: the real wrapper around the stand-in


class TestTheRun:
    def test_the_arguments_are_upstreams_effector_mode_on_a_mature_sequence(self, tmp_path: Path, installed: Path):
        run = lz.run_localizer([("G1", PROTEINS[GENES[0]])], tmp_path / "work", fresh_limit())
        seen = json.loads((tmp_path / "work" / "stand_in_seen.json").read_text(encoding="utf-8"))
        assert seen["argv"][0] == "-e" and seen["argv"][1] == "-M", "the mature sequence is given, never upstream's fixed -S 20"
        assert "-S" not in seen["argv"]
        assert run.results[0].identifier == "G1"

    def test_only_the_table_the_input_and_the_log_are_kept(self, tmp_path: Path, installed: Path):
        work = tmp_path / "work"
        lz.run_localizer([("G1", PROTEINS[GENES[0]])], work, fresh_limit())
        kept = {p.name for p in work.iterdir()}
        assert kept == {"input.faa", lz.TABLE_FILE, "localizer.log", "stand_in_seen.json"}
        assert not (work / "out").exists() and not (work / "tmp").exists(), "upstream's output folder and scratch directory are removed"

    def test_the_environment_is_the_helper_environments(self, tmp_path: Path, installed: Path):
        lz.run_localizer([("G1", PROTEINS[GENES[0]])], tmp_path / "work", fresh_limit())
        seen = json.loads((tmp_path / "work" / "stand_in_seen.json").read_text(encoding="utf-8"))
        assert seen["java_home"].endswith("lib/jvm")
        assert seen["path"][0].endswith("bin") and seen["path"][1].endswith("lib/jvm/bin"), "pepstats, perl and java are started by name"
        assert seen["pythonpath"] is None and seen["java_tool_options"] is None
        assert seen["nobytecode"] == "1", "no bytecode is written into the asset root"
        assert seen["tmp"].startswith(str(tmp_path / "work" / "tmp")), "TMPDIR is the run's scratch directory"
        assert seen["script_dir"] == str((installed / lz.SCRIPT).parent), "upstream imports its sibling modules from its own directory"

    def test_a_table_that_does_not_name_the_proteins_given_is_refused(self, tmp_path: Path, installed: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(lz, "parse_table", lambda _text: [lz.LocalizerResult("OTHER", ())])
        with pytest.raises(lz.LocalizerError, match="not, in order"):
            lz.run_localizer([("G1", PROTEINS[GENES[0]])], tmp_path / "work", fresh_limit())

    def test_an_exit_zero_with_no_results_file_is_refused_because_upstreams_usage_exits_zero(self, tmp_path: Path, installed: Path):
        (installed / lz.SCRIPT).write_text("import sys\nprint('usage: ...')\nsys.exit()\n", encoding="utf-8")
        with pytest.raises(lz.LocalizerError, match="wrote no Results.txt"):
            lz.run_localizer([("G1", PROTEINS[GENES[0]])], tmp_path / "work", fresh_limit())

    def test_no_protein_is_refused(self, tmp_path: Path, installed: Path):
        with pytest.raises(lz.LocalizerError, match="no protein"):
            lz.run_localizer([], tmp_path / "work", fresh_limit())


# --------------------------------------------------------------------------------------------------------------------
# The rows


class TestTheRows:
    def test_a_transit_peptide_row_carries_the_window_in_the_full_protein(self):
        """Measured on upstream's own ToxA: -M on the protein stripped by 20 reports 42-110, which is 62-130 in the full protein."""
        call = lz.LocalizerCall(lz.CHLOROPLAST, probability=0.877, start=42, end=110)
        row = annotator.call_row(call, "plant", _signal(20))
        assert (row["q_start"], row["q_end"]) == (62, 130)
        assert (row["qualifiers"]["mature_start"], row["qualifiers"]["mature_end"]) == (42, 110)
        assert row["score"] == 0.877 and row["score_kind"] == "probability"
        assert row["method"] == lz.localizer_method() == "upstream:localizer@1.0.5"

    def test_the_mapping_back_is_the_signal_peptides_length(self):
        assert annotator.window_in_protein(42, 110, 20) == (62, 130)
        assert annotator.window_in_protein(None, None, 20) == (None, None)

    def test_the_nucleus_has_no_probability_and_no_window(self):
        row = annotator.call_row(lz.LocalizerCall(lz.NUCLEUS, motifs=("KRKR",)), "plant", _signal())
        assert row["score"] is None and row["q_start"] is None and row["score_kind"] is None
        assert row["qualifiers"]["nls_motifs"] == ["KRKR"]
        assert "no probability for the nucleus" in row["qualifiers"]["probability_note"]

    def test_every_row_says_the_compartment_is_the_plant_cells(self):
        for row in (
            annotator.call_row(lz.LocalizerCall(lz.CHLOROPLAST, probability=0.9, start=1, end=9), "plant", _signal()),
            annotator.no_call_row("plant", _signal()),
            annotator.not_assessed_row("plant", None, "no signal peptide"),
        ):
            assert row["qualifiers"]["compartment_of"] == "plant cell"
            assert "not where it goes in the fungus" in row["qualifiers"]["plant_cell_note"]
            assert row["level_hint"] == "E4"

    def test_a_row_for_a_protein_localizer_was_not_asked_about_carries_funsuites_own_method(self):
        """Any result not produced by the upstream tool says so in its method (AGENTS.md)."""
        row = annotator.not_assessed_row("plant", None, "no signal peptide is recorded")
        assert row["method"] == annotator.SCOPE_METHOD == "funsuite-heuristic:localizer-scope"
        assert row["tool"] == "funsuite" and row["feature_id"] == hlb.NOT_ASSESSED
        assert row["qualifiers"]["assessed"] is False

    def test_a_call_row_carries_upstreams_method_and_version(self):
        row = annotator.call_row(lz.LocalizerCall(lz.NUCLEUS, motifs=("KRKR",)), "plant", _signal())
        assert row["tool"] == lz.LOCALIZER_TOOL and row["tool_version"] == lz.LOCALIZER_VERSION

    def test_one_row_per_compartment_called_and_the_negative_is_stated(self):
        results = [lz.LocalizerResult(KEYS[GENES[0]], (lz.LocalizerCall(lz.CHLOROPLAST, probability=0.9, start=1, end=9),)), lz.LocalizerResult(KEYS[GENES[1]], ())]
        chosen = {KEYS[GENES[0]]: (_signal(), None), KEYS[GENES[1]]: (_signal(), None), KEYS[GENES[4]]: (None, "no signal peptide is recorded")}
        rows = annotator.rows_from_results(results, chosen, "plant")
        assert [r["feature_id"] for r in rows[KEYS[GENES[0]]]] == [lz.CHLOROPLAST]
        assert [r["feature_id"] for r in rows[KEYS[GENES[1]]]] == [hlb.NO_CALL]
        assert [r["feature_id"] for r in rows[KEYS[GENES[4]]]] == [hlb.NOT_ASSESSED]

    def test_a_protein_the_tool_wrote_no_line_for_is_not_assessed_never_a_negative(self):
        rows = annotator.rows_from_results([], {KEYS[GENES[0]]: (_signal(), None)}, "plant")
        (row,) = rows[KEYS[GENES[0]]]
        assert row["feature_id"] == hlb.NOT_ASSESSED and "wrote no line" in row["qualifiers"]["not_assessed_reason"]

    def test_the_feature_type_is_the_vocabularys_and_the_evidence_class_comes_from_it(self):
        entry = vocabulary().feature_types[hlb.HOST_LOCALIZATION_PREDICTION]
        (emitter,) = [e for e in entry.emitters if e.annotator == ANNOTATOR]
        assert emitter.evidence_class == "ml_prediction" and entry.scopes == ("gene",)
        assert annotator.call_row(lz.LocalizerCall(lz.NUCLEUS, motifs=("K",)), "plant", _signal())["evidence_class"] == "ml_prediction"


# --------------------------------------------------------------------------------------------------------------------
# Through the real runner: the host gate and the tables


class TestTheHostGate:
    @pytest.mark.parametrize("host", ["animal", "unknown"])
    def test_it_runs_nothing_and_says_why(self, tmp_path: Path, installed: Path, host: str):
        sample = _tree(tmp_path)
        report = _run(sample, host=host)
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["ran"] is False and summary["host_gate_reason"]
        assert LocalizerCounter.processes == 0, "no LOCALIZER process starts under a host context that does not run it"
        runs = report.metadata.get("tool_runs") or {}
        for record in runs.values():
            if isinstance(record, dict) and record.get("tool") == lz.LOCALIZER_TOOL:
                assert record.get("status") == "not_requested" and record.get("reason")

    @pytest.mark.parametrize("host", ["plant", "both"])
    def test_it_runs_under_a_plant_host(self, tmp_path: Path, installed: Path, host: str):
        report = _run(_tree(tmp_path), host=host)
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["ran"] is True and summary["host_gate_reason"] is None

    def test_the_gate_sentence_is_the_shared_helpers(self):
        assert annotator.gate_reason("animal") == hc.host_gate_reason("animal", ("plant",), annotator.GATE_WHAT)
        assert annotator.gate_reason("plant") is None and annotator.gate_reason("both") is None

    def test_the_tool_is_verified_only_under_a_host_that_runs_it(self):
        assert HostLocalization.required_tools_for(None, "plant") == (lz.TOOL,)
        assert HostLocalization.required_tools_for(None, "both") == (lz.TOOL,)
        assert HostLocalization.required_tools_for(None, "animal") == ()
        assert HostLocalization.required_tools_for(None, "unknown") == ()
        assert HostLocalization.required_tools_for(None, None) == (lz.TOOL,), "a caller that names no host narrows nothing"

    def test_the_preflight_of_every_path_leaves_it_out_under_an_animal_host(self):
        names = ["interproscan_ingest", "localization", ANNOTATOR]
        assert lz.TOOL in annotator_tools(names, None, "plant")
        assert lz.TOOL not in annotator_tools(names, None, "animal")
        left_out = dict(tools_left_out_for_host(names, "animal"))
        assert lz.TOOL in left_out and ANNOTATOR in left_out[lz.TOOL]

    def test_the_step_preflight_asks_for_it_under_a_plant_host(self):
        names = ["interproscan_ingest", "localization", ANNOTATOR]
        assert lz.TOOL in required_tools_for_step("bgc_annotate", annotators=names, host_context="plant")
        assert lz.TOOL not in required_tools_for_step("bgc_annotate", annotators=names, host_context="animal")


class TestThroughTheRunner:
    def test_without_localizations_rows_every_protein_is_recorded_not_assessed(self, tmp_path: Path, installed: Path):
        """The runner hands no ``localization`` rows when it did not run, so nothing is asked about and the reason is recorded."""
        sample = _tree(tmp_path)
        _run(sample)
        rows = _table(sample)
        assert {r["feature_id"] for r in rows} == {hlb.NOT_ASSESSED}
        assert LocalizerCounter.processes == 0, "no process starts when there is nothing to ask about"
        assert all("did not run in this step run" in r["qualifiers"]["not_assessed_reason"] for r in rows)

    def test_the_summary_counts_what_was_asked_and_why_the_rest_was_not(self, tmp_path: Path, installed: Path):
        report = _run(_tree(tmp_path))
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["proteins"]["in_scope"] == len(GENES) and summary["proteins"]["asked"] == 0
        assert summary["proteins"]["not_assessed"] == len(GENES)
        assert sum(summary["not_assessed_reasons"].values()) == len(GENES)
        assert summary["compartment_of"] == "plant cell" and summary["nucleus_has_no_probability"] is True

    def test_the_rows_validate_against_the_contract(self, tmp_path: Path, installed: Path):
        sample = _tree(tmp_path)
        _run(sample)
        assert _table(sample), "the annotator wrote its evidence table"


class TestTheAnnotatorDirectly:
    """``annotate`` with ``localization``'s rows supplied: the real stand-in process on the real mature sequences."""

    def test_it_asks_only_about_the_proteins_with_a_signal_peptide(self, tmp_path: Path, installed: Path):
        sample = _tree(tmp_path)
        instance = HostLocalization()
        context = _context(sample)
        instance.describe(context)
        proteins = list(context.proteins.values())
        rows = instance.annotate(proteins, tmp_path / "work", context)
        asked = json.loads((tmp_path / "work" / "stand_in_seen.json").read_text(encoding="utf-8"))
        assert len(asked["lengths"]) == 5, "five of the six proteins have a recorded signal peptide"
        assert [r["feature_id"] for r in rows[KEYS[GENES[4]]]] == [hlb.NOT_ASSESSED]
        assert all(r["feature_id"] != hlb.NOT_ASSESSED for r in rows[KEYS[GENES[0]]])

    def test_the_sequence_given_is_the_mature_one(self, tmp_path: Path, installed: Path):
        sample = _tree(tmp_path)
        instance = HostLocalization()
        context = _context(sample)
        instance.describe(context)
        instance.annotate(list(context.proteins.values()), tmp_path / "work", context)
        written = (tmp_path / "work" / "input.faa").read_text(encoding="utf-8")
        assert PROTEINS[GENES[0]][20:] in written
        assert PROTEINS[GENES[0]] not in written, "the signal peptide is cut off before LOCALIZER sees it"

    def test_the_description_records_the_digest_of_every_protein(self, tmp_path: Path, installed: Path):
        context = _context(_tree(tmp_path))
        description = HostLocalization().describe(context)
        assert description.protein_digests[KEYS[GENES[4]]] == "skip"
        assert description.protein_digests[KEYS[GENES[0]]] == "mature:20"

    def test_a_reread_runs_no_process(self, tmp_path: Path, installed: Path):
        sample = _tree(tmp_path)
        instance = HostLocalization()
        context = _context(sample)
        instance.describe(context)
        proteins = list(context.proteins.values())
        first = instance.annotate(proteins, tmp_path / "work", context)
        before = LocalizerCounter.processes
        again = instance.reread(proteins, tmp_path / "work", context)
        assert LocalizerCounter.processes == before, "a reread reads the kept table and starts nothing"
        assert [r["feature_id"] for r in again[KEYS[GENES[0]]]] == [r["feature_id"] for r in first[KEYS[GENES[0]]]]

    def test_a_reread_of_a_lost_table_is_an_error(self, tmp_path: Path, installed: Path):
        context = _context(_tree(tmp_path))
        instance = HostLocalization()
        instance.describe(context)
        with pytest.raises(lz.LocalizerError, match="unreadable"):
            instance.reread(list(context.proteins.values()), tmp_path / "empty", context)

    def test_under_an_animal_host_it_writes_no_row_at_all(self, tmp_path: Path, installed: Path):
        context = _context(_tree(tmp_path), host="animal")
        instance = HostLocalization()
        instance.describe(context)
        rows = instance.annotate(list(context.proteins.values()), tmp_path / "work", context)
        assert all(made == [] for made in rows.values())
        assert LocalizerCounter.processes == 0


# --------------------------------------------------------------------------------------------------------------------
# The blocks reconciliation builds, and the exports


class TestTheBlocks:
    def _rows(self, tag: str, calls: tuple[lz.LocalizerCall, ...], signal: annotator.SignalPeptide | None = None) -> list[AnnotationEvidence]:
        signal = signal or _signal()
        made = [annotator.call_row(call, "plant", signal) for call in calls] or [annotator.no_call_row("plant", signal)]
        return [_evidence(tag, **row) for row in made]

    def test_a_genes_block_copies_the_calls_with_the_window_in_the_full_protein(self):
        rows = self._rows(GENES[0], (lz.LocalizerCall(lz.CHLOROPLAST, probability=0.999, start=100, end=121),))
        block = hlb.gene_block(rows)
        assert block is not None and block.status == "assessed" and block.compartments == ["chloroplast"]
        (call,) = block.calls
        assert (call.start, call.end) == (120, 141) and (call.mature_start, call.mature_end) == (100, 121)
        assert block.signal_peptide_end == 20 and block.signal_peptide_source == "SignalP"

    def test_the_compartments_are_listed_in_one_order_whatever_the_rows_order(self):
        calls = (lz.LocalizerCall(lz.NUCLEUS, motifs=("K",)), lz.LocalizerCall(lz.CHLOROPLAST, probability=0.9, start=1, end=9))
        block = hlb.gene_block(self._rows(GENES[0], calls))
        assert block is not None and block.compartments == ["chloroplast", "nucleus"]

    def test_assessed_with_no_compartment_is_a_result_not_missing_data(self):
        block = hlb.gene_block(self._rows(GENES[0], ()))
        assert block is not None and block.status == "assessed" and block.compartments == []

    def test_a_gene_with_no_row_has_no_block_which_is_not_recorded(self):
        assert hlb.gene_block([]) is None

    def test_a_not_assessed_row_gives_a_block_that_says_why(self):
        row = annotator.not_assessed_row("plant", None, "no signal peptide is recorded for this protein")
        block = hlb.gene_block([_evidence(GENES[4], **row)])
        assert block is not None and block.status == "not_assessed" and block.calls == []
        assert block.reason is not None and "no signal peptide" in block.reason

    def test_every_summary_says_it_is_not_the_fungal_cell(self):
        for block in (
            hlb.gene_block(self._rows(GENES[0], (lz.LocalizerCall(lz.CHLOROPLAST, probability=0.9, start=1, end=9),))),
            hlb.gene_block(self._rows(GENES[0], ())),
            hlb.gene_block([_evidence(GENES[4], **annotator.not_assessed_row("plant", None, "no signal peptide"))]),
        ):
            assert block is not None and "fungus" in block.summary

    def test_the_block_is_reconciliations_own_rule(self):
        block = hlb.gene_block(self._rows(GENES[0], ()))
        assert block is not None and block.method == "funsuite-heuristic:host-localization-block" and block.rule_version == "2"

    def test_the_bgc_block_counts_the_genes_per_compartment(self):
        first = hlb.gene_block(self._rows(GENES[0], (lz.LocalizerCall(lz.CHLOROPLAST, probability=0.9, start=1, end=9),)))
        second = hlb.gene_block(self._rows(GENES[1], (lz.LocalizerCall(lz.NUCLEUS, motifs=("KRKR",)),)))
        third = hlb.gene_block(self._rows(GENES[2], ()))
        fourth = hlb.gene_block([_evidence(GENES[4], **annotator.not_assessed_row("plant", None, "no signal peptide"))])
        block = hlb.bgc_block([(GENES[0], first), (GENES[1], second), (GENES[2], third), (GENES[4], fourth)])
        assert block is not None
        assert block.genes_assessed == 3 and block.genes_not_assessed == 1
        assert block.by_compartment == {"chloroplast": 1, "nucleus": 1}
        assert [gene.locus_tag for gene in block.genes] == [GENES[0], GENES[1]], "only the genes with a call are listed"
        assert block.genes[0].chloroplast_probability == 0.9 and block.genes[1].chloroplast_probability is None

    def test_a_bgc_whose_genes_were_all_asked_and_none_called_keeps_a_block(self):
        block = hlb.bgc_block([(GENES[0], hlb.gene_block(self._rows(GENES[0], ())))])
        assert block is not None and block.genes == [] and block.genes_assessed == 1
        assert "called no compartment" in block.summary

    def test_a_bgc_none_of_whose_proteins_was_asked_about_names_the_signal_peptide_that_counts(self):
        reason = annotator.not_asked_reason(PHOBIUS_ONLY)
        refused = hlb.gene_block([_evidence(GENES[4], **annotator.not_assessed_row("plant", None, reason))])
        block = hlb.bgc_block([(GENES[4], refused)])
        assert block is not None and block.genes_assessed == 0 and block.not_assessed_reasons == {reason: 1}
        assert "1 gene(s) have no signal peptide SignalP 6 or TargetP 2.0 recorded, or could not be assessed" in block.summary

    def test_a_bgc_with_no_gene_block_has_none_which_is_not_recorded(self):
        assert hlb.bgc_block([(GENES[0], None)]) is None


class TestTheExports:
    def _block(self, calls: tuple[lz.LocalizerCall, ...]):
        rows = [_evidence(GENES[0], **annotator.call_row(call, "plant", _signal())) for call in calls]
        return hlb.gene_block(rows or [_evidence(GENES[0], **annotator.no_call_row("plant", _signal()))])

    def test_a_transit_peptide_is_written_with_its_probability_and_window(self):
        block = self._block((lz.LocalizerCall(lz.CHLOROPLAST, probability=0.999, start=100, end=121),))
        assert host_localization_text(block) == "chloroplast(0.999)"
        assert host_localization_window_text(block) == "chloroplast:120-141"

    def test_the_nucleus_is_written_without_a_probability_and_without_a_window(self):
        block = self._block((lz.LocalizerCall(lz.NUCLEUS, motifs=("KRKR",)),))
        assert host_localization_text(block) == "nucleus"
        assert host_localization_window_text(block) == ""

    def test_several_compartments_are_joined(self):
        block = self._block((lz.LocalizerCall(lz.CHLOROPLAST, probability=0.9, start=1, end=9), lz.LocalizerCall(lz.NUCLEUS, motifs=("K",))))
        assert host_localization_text(block) == "chloroplast(0.9);nucleus"

    def test_asked_and_called_nothing_is_none_and_not_asked_is_not_assessed(self):
        assert host_localization_text(self._block(())) == "none"
        refused = hlb.gene_block([_evidence(GENES[4], **annotator.not_assessed_row("plant", None, "no signal peptide"))])
        assert host_localization_text(refused) == "not_assessed"

    def test_a_gene_with_no_block_writes_nothing_never_none(self):
        assert host_localization_text(None) == ""
        assert host_localization_export_facts(None) == {}

    def test_the_export_fields_are_the_two_declared_ones(self):
        assert HOST_LOCALIZATION_GENE_EXPORT_FIELDS == ("fs_host_localization", "fs_host_localization_window")


# --------------------------------------------------------------------------------------------------------------------
# The wiring: the vocabulary, the policies, the defaults, setup


class TestTheWiring:
    def test_the_annotator_is_registered_and_default(self):
        assert ANNOTATORS[ANNOTATOR] is HostLocalization
        assert ANNOTATOR in default_annotator_names()

    def test_it_reads_localizations_rows_and_so_comes_after_it(self):
        order = list(vocabulary().annotators)
        assert HostLocalization.reads_rows == ("localization",)
        assert order.index("localization") < order.index(ANNOTATOR)

    def test_the_feature_type_informs_no_level(self):
        policies = yaml.safe_load((SRC / "resources" / "annotation_policies.yaml").read_text(encoding="utf-8"))
        assert hlb.HOST_LOCALIZATION_PREDICTION in policies["never_informs_level"]["feature_types"]

    def test_no_policy_reads_it(self):
        """It is deliberately not a classifier of the virulence axis: no measurement calibrates it (the card)."""
        p19 = yaml.safe_load((SRC / "resources" / "annotation_policies.yaml").read_text(encoding="utf-8"))["policies"]["P19"]
        assert hlb.HOST_LOCALIZATION_PREDICTION not in p19["classifier_kind"]
        assert hlb.HOST_LOCALIZATION_PREDICTION not in p19["classifier_tracks"]
        assert hlb.HOST_LOCALIZATION_PREDICTION not in p19["classifier_calibration"]
        assert ANNOTATOR not in p19["annotators"], "the virulence axis does not read this annotator"

    def test_the_level_is_capped_at_e4_by_its_evidence_class(self):
        assert annotator.LEVEL_HINT == "E4"

    def test_the_tool_is_known_to_setup_with_its_helper_environment(self):
        assert lz.TOOL in KNOWN_TOOLS
        assert SETUP_STEP_BY_TOOL[lz.TOOL].helpers == (lz.TOOL,)
        spec = TOOL_ENVS[lz.TOOL]
        assert spec.variable == lz.LOCALIZER_ENV_VAR and spec.carries_funsuite is False

    def test_the_environment_spec_pins_what_the_module_says_it_pins(self):
        spec = yaml.safe_load((REPO_ROOT / lz.LOCALIZER_ENV_FILE).read_text(encoding="utf-8"))
        assert spec["name"] == lz.LOCALIZER_ENV_NAME
        wanted = {name.split("=")[0].split(">")[0]: name for name in spec["dependencies"]}
        for package, version in lz.LOCALIZER_PINNED_VERSIONS.items():
            assert package in wanted, package
            if package != "perl":  # the perl pin is a range, as the cassis environment's is
                assert version in wanted[package], (package, wanted[package])

    def test_the_environment_carries_no_biopython(self):
        """Biopython 1.82 changed the letter sets and the return order of secondary_structure_fraction; the models were not retrained (the card)."""
        spec = yaml.safe_load((REPO_ROOT / lz.LOCALIZER_ENV_FILE).read_text(encoding="utf-8"))
        assert not any("biopython" in str(name) for name in spec["dependencies"])

    def test_the_pinned_commit_is_past_the_tag_on_purpose(self):
        assert lz.LOCALIZER_COMMIT == "f9ed4cb6061f148ccd8d1142628cfbad168926a8"
        assert lz.LOCALIZER_RELEASE_TAG == "v1.0.5" and lz.LOCALIZER_VERSION == "1.0.5"

    def test_the_options_are_constants_of_the_code(self):
        assert lz.TOOL in FIXED_SECTIONS
        assert TOOL_DEFAULTS[lz.TOOL] == {"mode": "effector", "mature_input": True, "refuse_ambiguous_residues": True}
        assert TOOL_TIMEOUTS_MIN[lz.TOOL] == 1440

    def test_every_pinned_file_is_named_once_with_a_size_and_a_sha256(self):
        pinned = lz.pinned_files()
        assert len(pinned) == 14
        assert all(size > 0 and len(digest) == 64 for size, digest in pinned.values())
        assert lz.SCRIPT in pinned and "Scripts/weka-3-6-12/weka.jar" in pinned
        assert all(name.startswith(("Scripts/", "LICENCE", "COPYING")) for name in pinned), "the Scripts/ layout is kept: upstream derives its paths from it"

    def test_the_pepstats_launcher_is_funsuites_own_file_not_a_pinned_one(self):
        assert lz.PEPSTATS_RELATIVE not in lz.pinned_files()
        assert "NOT an upstream file" in lz.PEPSTATS_LAUNCHER and "exec pepstats" in lz.PEPSTATS_LAUNCHER

    def test_the_cache_key_holds_the_pins_and_the_gate(self):
        parameters = annotator.run_parameters(None)
        assert parameters["localizer_commit"] == lz.LOCALIZER_COMMIT
        assert parameters["files_table_sha256"] == lz.files_table_sha256()
        assert parameters["weka"] == lz.WEKA_VERSION and parameters["host_gate"] is None
        assert "host_context" not in parameters, "a plant and a both run share the same models and the same tables"

    def test_the_reading_key_holds_the_rows_version_and_the_host_context(self):
        reading = annotator.reading_parameters("plant")
        assert reading == {"rows_version": annotator.ROWS_VERSION, "level_hint": "E4", "host_context": "plant"}


class TestThePreFlight:
    def test_a_missing_installation_is_a_failure_that_names_the_setup_command(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("FUNSUITE_LOCALIZER_DIR", str(tmp_path / "nothing"))
        problems = lz.missing_localizer_assets()
        assert problems and "funsuite setup --tools localizer" in problems[0]

    def test_it_downloads_nothing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("FUNSUITE_LOCALIZER_DIR", str(tmp_path / "nothing"))
        monkeypatch.setattr(lz.urllib.request, "urlopen", lambda *a, **k: pytest.fail("the pre-flight downloaded something"))
        assert lz.missing_localizer_assets()

    def test_the_health_record_has_the_check_tool_health_shape(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("FUNSUITE_LOCALIZER_DIR", str(tmp_path / "nothing"))
        monkeypatch.delenv("FUNSUITE_LOCALIZER_ENV", raising=False)
        status = lz.check_localizer_health()
        assert set(status) >= {"name", "ready", "binaries", "packages", "assets", "errors"}
        assert status["name"] == lz.TOOL and status["ready"] is False

    def test_a_launcher_that_is_not_the_one_funsuite_writes_is_a_problem(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        root = tmp_path / "assets"
        monkeypatch.setenv("FUNSUITE_LOCALIZER_DIR", str(root))
        lz.write_pepstats_launcher(root)
        (root / lz.PEPSTATS_RELATIVE).write_text("#!/bin/sh\nexec something-else\n", encoding="utf-8")
        problems = lz.localizer_asset_problems(root)["pepstats_launcher"]
        assert problems and "looks pepstats up at that exact path" in problems[0]

    def test_a_launcher_with_an_earlier_comment_and_the_same_commands_is_accepted(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        root = tmp_path / "assets"
        monkeypatch.setenv("FUNSUITE_LOCALIZER_DIR", str(root))
        path = lz.write_pepstats_launcher(root)
        earlier = lz.PEPSTATS_LAUNCHER.replace("(FunSuite-BGC-NP)", "(FunSuite-BGC-NP, an earlier version)")
        assert earlier != lz.PEPSTATS_LAUNCHER
        path.write_text(earlier, encoding="utf-8")
        assert lz.localizer_asset_problems(root)["pepstats_launcher"] == []
        assert lz.launcher_commands(earlier) == '#!/bin/sh\nexec pepstats "$@"'

    def test_the_launcher_is_written_executable(self, tmp_path: Path):
        path = lz.write_pepstats_launcher(tmp_path / "assets")
        assert os.access(path, os.X_OK)


# --------------------------------------------------------------------------------------------------------------------
# The real tool (needs `funsuite setup --tools localizer`)


@pytest.mark.integration
def test_the_installed_localizer_reproduces_its_own_documented_output():
    """The real program on its own test set must give the table upstream's README documents, ``ToxA Y (0.877 | 62-130)``.

    This is the measurement the pinned commit was chosen for: ``v1.0.5`` with a biopython at or after 1.82 loses that call.
    """
    problems = lz.missing_localizer_assets()
    if problems:
        pytest.skip(f"LOCALIZER is not installed: {problems[0]}")
    health = lz.check_localizer_health()
    if not health["ready"]:
        pytest.skip(f"the LOCALIZER environment is not ready: {health['errors'][:1]}")
    import tempfile

    fasta = lz.localizer_root() / lz.SELFTEST_FASTA
    sequences: dict[str, str] = {}
    current = None
    for line in fasta.read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            current = line[1:].strip()
            sequences[current] = ""
        elif current:
            sequences[current] += line.strip()
    with tempfile.TemporaryDirectory() as work:
        # upstream's -e cuts a fixed 20 residues; -M on the pre-stripped protein is the same prediction at mature coordinates
        run = lz.run_localizer([(name, seq[20:]) for name, seq in sequences.items()], Path(work), TimeLimit.fixed("test", 1800, "test"))
    found = {item.identifier: item for item in run.results}
    toxa = found["ToxA"].call(lz.CHLOROPLAST)
    assert toxa is not None and toxa.probability == 0.877
    assert annotator.window_in_protein(toxa.start, toxa.end, 20) == (62, 130), "the published window of upstream's README"
    crn15 = found["CRN15"].call(lz.NUCLEUS)
    assert crn15 is not None and crn15.motifs == ("KRKR",)
    assert found["Ecp2"].calls == () and found["AVR-Pii"].calls == ()
