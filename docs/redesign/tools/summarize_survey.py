"""Print a compact summary of a survey.js output file: every menu found in the rendered DOM, per route.

Usage: python3 summarize_survey.py <survey .out file> [--full]
"""
import json
import re
import sys

raw = open(sys.argv[1], encoding="utf-8").read()
full = "--full" in sys.argv
match = re.search(r"### Result\s*\n(.*)", raw, re.S)
text = (match.group(1) if match else raw).strip()
data = json.loads(text)
if isinstance(data, str):
    data = json.loads(data)
json.dump(data, open(sys.argv[1].replace(".out", ".json"), "w"), indent=1)

seen_header = False
for entry in data:
    info = entry["info"]
    doc = info["doc"]
    print(f"\n===== {entry['name']}  {info['hash']}  {('tab: ' + entry['tab']) if entry.get('tab') else ''}")
    print(f"  page {doc['clientWidth']}x{doc['scrollHeight']}  sideways page scroll: {doc['scrollWidth'] > doc['clientWidth']}  header {info['headerHeight']} px")
    for group in info["navs"] + info["tablists"] + info["toggles"] + info["radios"] + info["selects"]:
        if group["where"] == "header" and seen_header and not full:
            continue
        items = group.get("items", [])
        marks = []
        for item in items:
            state = "*" if (item.get("current") or item.get("selected") or item.get("pressed") or item.get("checked")) else ""
            marks.append(item["text"][:38] + state)
        overflow = ""
        if "overflowPx" in group and group["overflowPx"] > 1:
            overflow = f"  OVERFLOW {group['overflowPx']} px ({group['scrollWidth']} in {group['clientWidth']})"
        shown = marks if len(marks) <= 14 else marks[:12] + [f"... +{len(marks) - 12} more"]
        print(f"  [{group['kind']}|{group['where']}] {group.get('label')!r} y={group['box']['y']}{overflow}: " + " | ".join(shown))
    seen_header = True
    if info["disclosures"]:
        print("  details:", " | ".join(f"{d['text'][:44]}{'(open)' if d['open'] else ''}" for d in info["disclosures"][:12]),
              f"... +{len(info['disclosures']) - 12}" if len(info["disclosures"]) > 12 else "")
    if info["expanders"]:
        print("  expanders:", " | ".join(f"{e['text'][:40]}{'(open)' if e['expanded'] else ''}" for e in info["expanders"][:10]),
              f"... +{len(info['expanders']) - 10}" if len(info["expanders"]) > 10 else "")
    wide = [s for s in info["scrollers"] if s["where"] != "header" and s["role"] != "tablist"]
    if wide:
        print("  other sideways scrollers:", "; ".join(f"{s['tag']}[{s['role'] or ''} {s['label'] or ''}] holds {s['holds']} +{s['overflowPx']}px y={s['box']['y']}" for s in wide[:8]))
    links = {k: v for k, v in info["linkSummary"].items() if not k.startswith("header")}
    if links:
        print("  in-app links:", "; ".join(f"{k} x{v}" for k, v in list(links.items())[:10]))
    buttons = sorted(info["buttonSummary"].items(), key=lambda kv: -kv[1])
    print("  main buttons:", "; ".join(f"{k[:46]}{' x' + str(v) if v > 1 else ''}" for k, v in buttons[:26]),
          f"... +{len(buttons) - 26} kinds" if len(buttons) > 26 else "")
    print("  headings:", " / ".join(info["headings"][:14]))
