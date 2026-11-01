# T654 · f-BGM never opens its charts in the user's browser

**Status:** done (branch `t653-step0-no-sequenced-host-is-complete`, with T653; unit test of the process environment)

**Feature:** BGC Mining · f-BGM (`fbgm.py` `run_fbgm`)

Reported by the user on 2026-11-01, during the six-Starship pilot: "every time f-BGM find a BGC hit, it opens the result chart in my browser. please disable this option."

## Cause

Upstream's `src/result_analysis/generate_prediction_detail.py` (f-BGM `1d5430b`) draws each contig's confidence-score and putative-BGC charts with Bokeh: `output_file(<contig>.confidence_score.html)` / `output_file(<contig>.putative_BGC.html)` then `show(p)` (lines 656 and 720). `bokeh.io.show` saves the file and opens it with the default browser (Python's `webbrowser`), so every contig with a putative BGC opened a tab, from the CLI, Snakemake and a web job alike.

## Outcome

- `fbgm.FBGM_NO_BROWSER` (`{"BOKEH_BROWSER": "none"}`) is set on every f-BGM process `run_fbgm` starts, after the caller's environment. `BOKEH_BROWSER=none` is Bokeh's own setting (Bokeh 3.10.0 of `funsuite-fbgm`: `bokeh.util.browser.get_browser_controller` returns `DummyWebBrowser`): the HTML charts are still written into the run directory, nothing is opened. Upstream's code is not changed.
- Test: `tests/test_fbgm.py::test_run_fbgm_never_opens_a_browser` (the process environment carries the setting even when the caller's says otherwise).
