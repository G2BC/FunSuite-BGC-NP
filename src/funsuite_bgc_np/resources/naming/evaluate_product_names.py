#!/usr/bin/env python3
"""Measure policy P18's predicted names against the input products of a results tree (T476; docs/bgc_annotate.md section 29).

    python src/funsuite_bgc_np/resources/naming/evaluate_product_names.py <results/<sample>> [--review N] [--seed S]

Reads ``<sample>/bgc_annotate/bgc_annotate.json`` and nothing else. **The input product is used here for EVALUATION ONLY** (board
decision 34: it is never run-time evidence; no pipeline code imports this script). For the genes whose input product is informative
(``product_source`` ``input_annotation``) it prints how many have a predicted name and how often the predicted name agrees with the
input's product, exactly, after normalisation (case, punctuation, hedge words, the gene's symbol, generic tails such as "family
protein" and "domain-containing protein"), and in its head noun (the last word once trailing symbols and generic tails are gone;
synthetase = synthase); for the others, how many get a name and from which rung; and, with ``--review N``, N head-noun disagreements
drawn at random for a person to read. The numbers are a coarse instrument: a name at another level of generality ("cytochrome P450"
for "cytochrome P450 monooxygenase ftmC") counts as a disagreement of the head noun when the nouns differ.
"""

from __future__ import annotations

import argparse
import collections
import json
import random
import re
import sys
from pathlib import Path

HEDGE = re.compile(r"\b(putative|probable|possible|predicted|potential|likely|hypothetical)\b", re.IGNORECASE)
TAIL = re.compile(r"\s+(domain-containing protein|family protein|domain protein|protein|enzyme|family|domain)$")
SYMBOL = re.compile(r"^(?:[A-Za-z]{2,4}[0-9]+[A-Za-z]?|[a-z]{2,4}[A-Z]\w*|[A-Z]{2,6}[0-9]*)$")
NOT_SYMBOLS = {"ATP", "DNA", "RNA", "FAD", "SDR", "MFS", "ABC"}


def normalise(text: str, symbols: tuple[str | None, ...] = ()) -> str:
    text = HEDGE.sub(" ", text.lower())
    for symbol in symbols:
        if symbol:
            text = re.sub(r"\b" + re.escape(symbol.lower()) + r"\b", " ", text)
    text = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", text)).strip()
    for _ in range(2):
        text = TAIL.sub("", text)
    return re.sub(r"^(bifunctional|multifunctional) ", "", text)


def head_noun(text: str) -> str:
    words = [w for w in HEDGE.sub(" ", text).split() if w]
    while len(words) > 1 and SYMBOL.match(words[-1]) and words[-1] not in NOT_SYMBOLS:
        words.pop()
    last = (normalise(" ".join(words)).split() or [""])[-1]
    return {"synthetase": "synthase"}.get(last, last)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("sample_dir", type=Path)
    parser.add_argument("--review", type=int, default=0, help="print this many head-noun disagreements, drawn at random")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    report = json.loads((args.sample_dir / "bgc_annotate" / "bgc_annotate.json").read_text(encoding="utf-8"))
    informative, others = [], []
    for gene in report["genes"]:
        rung = (gene.get("predicted_product_source") or "none").removeprefix("funsuite:")
        (informative if gene.get("product_source") == "input_annotation" else others).append((gene, rung))
    named = [(g, r) for g, r in informative if g.get("predicted_product")]
    print(f"{args.sample_dir.name}: {len(informative)} genes keep an informative input product, {len(others)} do not")
    print(f"predicted names: {len(named)} of the informative, {sum(1 for g, _ in others if g.get('predicted_product'))} of the others")

    def agree(gene: dict, kind: str) -> bool:
        predicted, given = gene["predicted_product"], gene["product"]
        if kind == "exact":
            return predicted == given
        if kind == "normalised":
            return normalise(predicted, (gene.get("gene_name"),)) == normalise(given, (gene.get("gene_name"),))
        return bool(head_noun(predicted)) and head_noun(predicted) == head_noun(given)

    for kind in ("exact", "normalised", "head noun"):
        hits = sum(1 for g, _ in named if agree(g, kind))
        print(f"{kind:>10}: {hits} of {len(named)} ({100 * hits / max(len(named), 1):.1f} %), {100 * hits / max(len(informative), 1):.1f} % of all informative genes")
    by_rung: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0, 0, 0])
    for gene, rung in named:
        row = by_rung[rung]
        row[0] += 1
        row[1:] = [row[1] + agree(gene, "exact"), row[2] + agree(gene, "normalised"), row[3] + agree(gene, "head noun")]
    for rung, row in sorted(by_rung.items()):
        print(f"  {rung}: genes {row[0]}, exact {row[1]}, normalised {row[2]}, head noun {row[3]}")
    print("genes with no informative input product, by rung:", dict(sorted(collections.Counter(r for _, r in others).items())))
    if args.review:
        disagreements = [(g, r) for g, r in named if not agree(g, "head noun")]
        random.Random(args.seed).shuffle(disagreements)
        print(f"\n{len(disagreements)} head-noun disagreements; {min(args.review, len(disagreements))} drawn (seed {args.seed}):")
        for gene, rung in disagreements[: args.review]:
            print(f"{gene['locus_tag']}\t{rung}\t{gene.get('protein_class')}\tinput: {gene['product']}\tpredicted: {gene['predicted_product']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
