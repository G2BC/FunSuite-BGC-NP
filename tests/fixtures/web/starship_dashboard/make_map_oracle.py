"""The element map of the approved pages, as the mock-up tool draws it, for the TypeScript port to equal (T801): ``web/src/tests/elementMap.oracle.json``.

``python3 tests/fixtures/web/starship_dashboard/make_map_oracle.py <out.json>`` runs ``docs/redesign/tools/build_dashboards.py`` ``element_map`` (the function the approved pages ``f2`` to ``f4`` were
made with) over the snapshots of three Starships (``docs/redesign/mockups/data/dash_starship_<tag>.json``: ``example`` SSB002279.1, ``typical`` SSB000683.1, ``largest`` SSB000637.1, the longest element of the
batch, which takes three rows) and reads the rows of its HTML back: the ticks, the flags with the lane the search gave each, the gene outlines and the cluster brackets. ``web/src/tests/elementMap.test.mjs``
feeds the same inputs to ``utils/elementMap.ts`` and ``utils/flagLayout.ts`` and compares. Each record also keeps its inputs (the genes, components and clusters the page reads) in the app's field names.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "docs" / "redesign" / "tools"))
import build_dashboards as d  # noqa: E402

DATA = ROOT / "docs" / "redesign" / "mockups" / "data"
TAGS = {"example": "starship_example", "typical": "starship_typical", "largest": "starship_largest"}


def rows_of(html: str) -> list[dict]:
    rows = []
    for block in html.split('<div class="map-row">')[1:]:
        block = block.split("<section", 1)[0]
        ticks = [{"left": float(m[1]), "label": m[2], "side": m[0].strip() or "middle"} for m in re.findall(r'<span class="tick( start| end)?" style="left:([\d.]+)%">([^<]*)</span>', block)]
        flags = []
        for m in re.finditer(r'<(?:a|span) class="flag( right)?"[^>]*style="left:([\d.]+)%;--lane:(\d+)">', block):
            name = re.search(r"<span>([^<]*)</span>", block[m.end():])[1]
            flags.append({"left": float(m[2]), "lane": int(m[3]), "leftOfStem": bool(m[1]), "name": name})
        genes = re.findall(r'<polygon points="([^"]*)"', block)
        brackets = []
        for m in re.finditer(r'<a class="span-mark( right)?" href="[^"]*" style="left:([\d.]+)%;width:([\d.]+)%" aria-label="([^"]*)"><span class="lab">(.*?)</span></a>', block, flags=re.S):
            label = re.sub(r"<[^>]+>", " ", m[5]).split()
            brackets.append({"left": float(m[2]), "width": float(m[3]), "right": bool(m[1]), "label": " ".join(label)})
        words = re.search(r'aria-label="Genes of the element, ([^"]*)"', block)
        rows.append({"ticks": ticks, "flags": flags, "genes": genes, "brackets": brackets, "words": words[1] if words else None})
    return rows


def main(out: str) -> None:
    records = {}
    for tag, name in TAGS.items():
        dash = json.loads((DATA / f"dash_{name}.json").read_text(encoding="utf-8"))
        html = d.element_map(dash, {})
        clusters = d.detected(dash)
        records[tag] = {
            "length": dash["gene_prediction"]["input_length_bp"],
            "genes": [{"locusTag": g["locus_tag"], "start": g["start"], "end": g["end"], "strand": g["strand"], "role": g["role"], "productName": g.get("product")} for g in dash["genes"]],
            "components": [
                {"family": c["family"], "state": c["state"], "locusTag": c.get("locus_tag"), "start": c["start"], "end": c["end"], "captainCall": c.get("captain_call"), "captainFamily": c.get("captain_family")}
                for c in dash.get("components") or []
            ],
            "clusters": [{"id": c["id"], "classWord": c["class"], "shortId": d.short_id(c["id"]), "start": c["start"], "end": c["end"]} for c in clusters],
            "rows": rows_of(html),
        }
        print(tag, len(records[tag]["genes"]), "genes", len(records[tag]["rows"]), "rows", [len(r["flags"]) for r in records[tag]["rows"]], "flags")
    Path(out).write_text(json.dumps({"made_by": "tests/fixtures/web/starship_dashboard/make_map_oracle.py: build_dashboards.element_map of the approved pages, read back", "records": records}, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
