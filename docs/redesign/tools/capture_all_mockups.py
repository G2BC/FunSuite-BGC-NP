"""Build the mock-ups, measure them in a real browser and take every screenshot the proposal shows.

Usage: python3 docs/redesign/tools/capture_all_mockups.py
Needs node and the project's Playwright MCP server (pw.mjs starts it headless). No FunSuite server is needed: the
pages are opened from disk. It runs four things in order:

  1. build_mockups.py without the width rules, then capture_mockups.js in mode "widths": the natural width of every
     item of the view menu, written to mockups/data/view_widths.json;
  2. build_mockups.py again: each page now carries the width rules of its More menu;
  3. the screenshots: the navigation pages and the three dashboards at 1280, 1440 and 1920 px (a dashboard from top to
     bottom), the genome dashboard with the alternative opening figure, the largest Starship and the gene table at 1280
     and 1920 px, the dark dashboards at 1440 px, the More menu at 1100 and 1024 px, the stress pages (derived data) at
     1280 and 1440 px, five pages at 1024 and 390 px;
  4. measurements without screenshots: narrow windows (1152, 768, 320 px), a 1280 px window that loses 17 px to a
     classic scrollbar (the page is laid out at 1263 px) and the same with the web fonts refused (system fonts); the
     sectioned dashboards also at 1100, 768 and 600 px, between the widths that are photographed.

Everything measured is written to mockups/screenshots/measurements.json; each row names the run it belongs to.
"""
import json
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
MOCKUPS = TOOLS.parent / "mockups"
SHOTS = MOCKUPS / "screenshots"
BASE = MOCKUPS.as_uri()

MAIN = ["a1-cluster-bgc-mining", "a2-cluster-picker-open", "a3-all-clusters", "a4-starship-chemical-structure", "a5-sample-picker-open",
        "a6-cluster-bgc-mining-dark", "b1-side-rail-cluster-bgc-mining"]
# The dashboards and the Starship's gene table are photographed from top to bottom: they are taller than a window.
DASHBOARDS = ["d1-genome-dashboard", "d2-starship-dashboard-no-cluster", "d3-starship-dashboard-one-cluster"]
TALL = DASHBOARDS + ["d4-starship-dashboard-largest", "d7-genome-dashboard-compact", "d5-genome-dashboard-dark", "d6-starship-dashboard-dark", "a7-starship-genes",
                    "e1-genome-dashboard-charts", "e2-starship-dashboard-charts", "e3-starship-dashboard-charts-no-cluster", "e4-genome-dashboard-charts-dark",
                    "e5-starship-dashboard-charts-largest", "f1-genome-dashboard-sections", "f2-starship-dashboard-sections", "f3-starship-dashboard-sections-no-cluster",
                    "f4-starship-dashboard-sections-dark", "f5-genome-dashboard-sections-dark"]
STRESS = ["a9-stress-long-ids", "a10-stress-all-clusters"]
# One page of each menu: the natural widths of its items decide what goes into More, and at which width.
KINDS = {"a1-cluster-bgc-mining": "cluster", "a4-starship-chemical-structure": "cluster_starship", "d1-genome-dashboard": "genome",
         "d2-starship-dashboard-no-cluster": "starship"}


def browser(args):
    done = subprocess.run(["node", str(TOOLS / "pw.mjs"), "run", str(TOOLS / "capture_mockups.js"), json.dumps(args)],
                          capture_output=True, text=True, timeout=900, check=False)
    text = done.stdout
    try:
        return json.loads(json.loads(text[text.index("### Result") + len("### Result"):].strip()))
    except (ValueError, json.JSONDecodeError):
        sys.exit(f"the browser run failed:\n{text[:1500]}\n{done.stderr[:1500]}")


def build():
    subprocess.run([sys.executable, str(TOOLS / "build_mockups.py")], check=True, stdout=subprocess.DEVNULL)


def capture(label, pages, sizes, shots=True, block_fonts=False):
    args = {"base": BASE, "mode": "capture", "pages": pages, "sizes": sizes, "blockFonts": block_fonts, "fullPage": TALL}
    if shots:
        args["outDir"] = str(SHOTS)
    rows = browser(args)
    for row in rows:
        row["run"] = label
    print(f"{label}: {len(rows)} rows")
    return rows


def main():
    widths = MOCKUPS / "data" / "view_widths.json"
    widths.unlink(missing_ok=True)
    build()
    widths.write_text(json.dumps(browser({"base": BASE, "mode": "widths", "pages": list(KINDS), "kinds": KINDS}), indent=1) + "\n", encoding="utf-8")
    build()
    SHOTS.mkdir(exist_ok=True)
    for old in SHOTS.glob("*.png"):
        old.unlink()
    rows = []
    desktop = [[1280, 800], [1440, 900], [1920, 1080]]
    rows += capture("three widths", MAIN, desktop)
    rows += capture("dashboards, three widths", DASHBOARDS, desktop)
    rows += capture("the genome dashboard, alternative opening figure", ["d7-genome-dashboard-compact"], [[1280, 800], [1920, 1080]])
    charts = ["e1-genome-dashboard-charts", "e2-starship-dashboard-charts", "e3-starship-dashboard-charts-no-cluster"]
    rows += capture("chart-first dashboards, three widths", charts, desktop)
    rows += capture("chart-first dashboards, other cases", ["e4-genome-dashboard-charts-dark", "e5-starship-dashboard-charts-largest"], [[1440, 900]])
    rows += capture("chart-first dashboards, narrow windows", charts, [[1024, 768], [390, 844], [320, 640]])
    sectioned = ["f1-genome-dashboard-sections", "f2-starship-dashboard-sections", "f3-starship-dashboard-sections-no-cluster"]
    rows += capture("sectioned dashboards, three widths", sectioned, desktop)
    rows += capture("sectioned dashboards, dark theme", ["f4-starship-dashboard-sections-dark", "f5-genome-dashboard-sections-dark"], [[1440, 900]])
    rows += capture("sectioned dashboards, narrow windows", sectioned, [[1024, 768], [390, 844], [320, 640]])
    rows += capture("sectioned dashboards, 1280 px window with a 17 px classic scrollbar, measured only", sectioned, [[1263, 800]], shots=False)
    rows += capture("sectioned dashboards, widths between the photographed ones, measured only", sectioned, [[1100, 800], [768, 1024], [600, 900]], shots=False)
    rows += capture("the largest Starship (real data)", ["d4-starship-dashboard-largest"], [[1280, 800], [1920, 1080]])
    rows += capture("the Starship's gene table", ["a7-starship-genes"], [[1280, 800], [1920, 1080]])
    rows += capture("dark theme", ["d5-genome-dashboard-dark", "d6-starship-dashboard-dark"], [[1440, 900]])
    rows += capture("More menu", ["a8-more-menu-open"], [[1100, 800], [1024, 768]])
    rows += capture("stress, derived data", STRESS, [[1280, 800], [1440, 900]])
    rows += capture("application page", ["a11-application-page"], [[1280, 800]])
    rows += capture("narrow windows", ["a1-cluster-bgc-mining", "a3-all-clusters", "d1-genome-dashboard", "d2-starship-dashboard-no-cluster", "d3-starship-dashboard-one-cluster"],
                    [[1024, 768], [390, 844]])
    everything = MAIN[:6] + ["a7-starship-genes", "a8-more-menu-open"] + STRESS + TALL[:5]
    rows += capture("narrow windows, measured only", everything, [[1152, 800], [768, 1024], [320, 640]], shots=False)
    rows += capture("1280 px window with a 17 px classic scrollbar (layout 1263 px), measured only", everything, [[1263, 800]], shots=False)
    rows += capture("web fonts refused (system fonts), measured only",
                    ["a1-cluster-bgc-mining", "a3-all-clusters", "a4-starship-chemical-structure", "a7-starship-genes"] + TALL[:5], [[1280, 800], [1263, 800]],
                    shots=False, block_fonts=True)
    (SHOTS / "measurements.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")

    # The checks the proposal states: nothing leaves the window, at any width measured
    def problems(test):
        return [(row["page"], row["width"], row["run"]) for row in rows if test(row)]
    checks = {
        "pages that scroll sideways": problems(lambda r: r["pageOverflow"] > 0),
        "context bars that overflow": problems(lambda r: r["contextBar"] and (r["contextBar"]["scroll"] > r["contextBar"]["client"] or (r["contextRight"] or 0) > r["layoutWidth"])),
        "view menus that overflow": problems(lambda r: r["page"][0] in "ad" and r["viewBar"] and (r["viewBar"]["scroll"] > r["viewBar"]["client"] or (r["lastViewRight"] or 0) > r["layoutWidth"])),
        "open panels that leave the window": problems(lambda r: any(p["left"] < 0 or p["right"] > r["layoutWidth"] for p in r["popovers"])),
        "content wider than its box": problems(lambda r: bool(r.get("overflowing"))),
        "labels of the element map that meet": problems(lambda r: r["width"] >= 1280 and (r.get("flagOverlaps") or r.get("flagsOutside"))),
        "marks of a figure drawn with no size": problems(lambda r: bool(r.get("emptyMarks"))),
    }
    for name, found in checks.items():
        print(f"{name}: {found if found else 'none'}")
    print(f"{len(rows)} measurements, {len(list(SHOTS.glob('*.png')))} screenshots")
    if any(checks.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
