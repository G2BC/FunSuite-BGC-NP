import sys
from pathlib import Path

from funsuite_bgc_np.reporting import PipelineReporter


def test_reporter_captures_tool_output_in_a_structured_log(tmp_path: Path) -> None:
    reporter = PipelineReporter(tmp_path)
    log = reporter.start_tool(1, 1, 2, "example")

    reporter.run_command([sys.executable, "-c", "print('tool output')"], log_file=log)
    reporter.complete_tool(1, 1, 2, "example")
    reporter.close()

    assert "tool output" in log.read_text()
    assert "Exit code: 0" in log.read_text()
    assert reporter.initialization_log.is_file()


def test_reporter_progress_and_initialization_separation(
    tmp_path: Path, capsys
) -> None:
    reporter = PipelineReporter(tmp_path)
    reporter.initialization("Verifying binaries...")
    reporter.complete_initialization()

    log1 = reporter.start_tool(1, 1, 2, "antiSMASH (sample_01)")
    reporter.progress("Scanned 1 contig(s)", log_file=log1)
    reporter.progress("Identified 3 BGC region(s)", log_file=log1)
    reporter.complete_tool(1, 1, 2, "antiSMASH (sample_01)", details="results/antismash/sample_01")

    log2 = reporter.start_tool(1, 2, 2, "CASSIS (sample_01)")
    reporter.progress("SMIPS: detected 2 anchor gene(s)", log_file=log2)
    reporter.progress("CASSIS: delimited 2 BGC cluster(s)", log_file=log2)
    reporter.complete_tool(1, 2, 2, "CASSIS (sample_01)", details="results/cassis/sample_01")

    reporter.complete_step(1)
    reporter.close()

    init_text = reporter.initialization_log.read_text()
    assert "Verifying binaries..." in init_text
    assert "All pre-flight checks passed" in init_text
    # Initialization log must NOT contain runtime analysis from tools
    assert "Scanned 1 contig(s)" not in init_text
    assert "Identified 3 BGC region(s)" not in init_text
    assert "SMIPS: detected 2 anchor gene(s)" not in init_text
    assert "CASSIS: delimited 2 BGC cluster(s)" not in init_text

    # Tool logs must contain their own respective progress messages
    log1_text = log1.read_text()
    assert "Scanned 1 contig(s)" in log1_text
    assert "Identified 3 BGC region(s)" in log1_text
    assert "SMIPS: detected 2 anchor gene(s)" not in log1_text

    log2_text = log2.read_text()
    assert "SMIPS: detected 2 anchor gene(s)" in log2_text
    assert "CASSIS: delimited 2 BGC cluster(s)" in log2_text
    assert "Identified 3 BGC region(s)" not in log2_text

    # Captured stdout must show formatted progress bullets
    captured = capsys.readouterr().out
    assert "• Scanned 1 contig(s)" in captured
    assert "• SMIPS: detected 2 anchor gene(s)" in captured
    assert "✓ Tool 1/2: antiSMASH (sample_01) -> results/antismash/sample_01" in captured
    assert "✓ Tool 2/2: CASSIS (sample_01) -> results/cassis/sample_01" in captured
