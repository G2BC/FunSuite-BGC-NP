"""The oracle of the strip scale (T802): ``web/src/tests/stripScale.oracle.json``.

``python3 tests/fixtures/web/starship_dashboard/make_strip_oracle.py <out.json>`` runs the function ``strip`` and ``short_number`` of the approved mock-ups' tool
(``docs/redesign/tools/build_sections.py``) over hand-written strips and over every regression endpoint of the real Deep-PK answers of the approved page
(``docs/redesign/mockups/data/viz_starship_example.json``: three compounds), and writes what it drew: for each strip the low and high ends, whether a value lies past a break, whether the scale
is logarithmic, and each mark (compound index, left in percent, lane) and each value set past a break (compound index, side). The web's ``utils/stripScale.ts`` must give the same.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "docs" / "redesign" / "tools"))
import build_sections as bs  # noqa: E402


def mark(k, style="", title=""):
    return f"<m k={k} style='{style}' title='{title}'>"


def drawn(pairs):
    names = {k: f"c{k}" for k, _ in pairs}
    html, beyond, log = bs.strip(pairs, names, mark)
    numbers = re.findall(r'<span class="mono rg-n">([^<]*)</span>', html)
    marks, past = [], []
    track = re.search(r'<span class="rg-track"[^>]*>(.*?)</span><span class="rg-off">', html, flags=re.S).group(1)
    for k, style in re.findall(r"<m k=(\d+) style='([^']*)'", track):
        left = float(re.search(r"left:([-\d.]+)%", style).group(1))
        lane = int(re.search(r"--lane:(\d+)", style).group(1))
        marks.append({"index": int(k), "left": left, "lane": lane})
    sides = re.findall(r'<span class="rg-off">(.*?)</span>', html, flags=re.S)
    for side, text in zip("lr", sides, strict=True):
        for k in re.findall(r"<m k=(\d+) ", text):
            past.append({"index": int(k), "side": side})
    lanes = int(re.search(r"--lanes:(\d+)", html).group(1))
    return {"pairs": [[k, x] for k, x in pairs], "low": numbers[0], "high": numbers[1], "beyond": beyond, "log": log, "marks": marks, "past": past, "lanes": lanes}


def main(out):
    cases = {
        "one compound": [(0, 3.5)],
        "two compounds": [(0, 1.0), (1, 4.0)],
        "equal values": [(0, 2.0), (1, 2.0), (2, 2.0)],
        "three compounds, a middle value of 120 keeps the scale linear": [(0, 0.5), (1, 120.0), (2, 90000.0)],
        "three compounds, a spread of a thousand times is logarithmic": [(0, 0.5), (1, 2.0), (2, 90000.0)],
        "three compounds, negative to positive on a log scale": [(0, -50000.0), (1, 3.0), (2, 2.0)],
        "four compounds, a spread of a thousand times is logarithmic, never broken": [(0, 0.2), (1, 0.9), (2, 3.0), (3, 7000.0)],
        "marks that cover each other take lanes": [(0, 1.0), (1, 1.2), (2, 1.3), (3, 5.0), (4, 5.1), (5, 9.0)],
        "five compounds, one far above": [(0, 1.0), (1, 1.2), (2, 1.4), (3, 1.6), (4, 800.0)],
        "five compounds, one far below and one far above": [(0, -900.0), (1, 4.0), (2, 4.4), (3, 4.8), (4, 5.0), (5, 5200.0)],
        "five compounds, no spread to measure from (median absolute deviation 0)": [(0, 2.0), (1, 2.0), (2, 2.0), (3, 2.0), (4, 8000000.0)],
        "five compounds, all alike": [(0, 1.0), (1, 1.1), (2, 1.2), (3, 1.3), (4, 1.4)],
        "values of a million and more": [(0, 3.0), (1, 2400000.0), (2, 1.5e9)],
    }
    viz = json.loads((ROOT / "docs" / "redesign" / "mockups" / "data" / "viz_starship_example.json").read_text(encoding="utf-8"))
    compounds = [m for c in viz["clusters"] for m in c["bioactivity"]["compounds"]]
    answered = [k for k, m in enumerate(compounds) if m["deeppk"]["endpoints"]]
    calls = [{e["name"]: e for e in compounds[k]["deeppk"]["endpoints"]} for k in answered]
    endpoints = sorted({(e["category"], e["name"]) for m in compounds for e in m["deeppk"]["endpoints"]})
    real = {}
    for category, name in endpoints:
        if not all(call.get(name, {}).get("task") == "regression" for call in calls if name in call):
            continue
        pairs = [(answered[i], call[name]["prediction"]) for i, call in enumerate(calls) if name in call and isinstance(call[name]["prediction"], (int, float))]
        if pairs:
            real[f"{category}: {name}"] = pairs
    out_data = {
        "made_by": "tests/fixtures/web/starship_dashboard/make_strip_oracle.py: the function strip of docs/redesign/tools/build_sections.py over hand-written strips and the real Deep-PK answers of SSB002279.1",
        "cases": {name: drawn(pairs) for name, pairs in cases.items()},
        "real": {name: drawn(pairs) for name, pairs in real.items()},
        "short_numbers": {str(x): bs.short_number(x) for x in (0, 0.004, 0.5, 1.0, 12.3456, 99.995, 100.0, 123.456, 999.9, 1000.4, 25000.0, -4.81, -0.1, -54.17, 999999.0, 1e6, 2.4e6, -3.3e8, 1.5e9, 79.18, 2859.0)},
    }
    Path(out).write_text(json.dumps(out_data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(out_data['cases'])} hand-written strips, {len(out_data['real'])} real endpoints")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
