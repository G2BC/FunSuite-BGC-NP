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
