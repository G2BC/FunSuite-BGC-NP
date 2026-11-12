"""Writes ``rows.json`` of this directory: the real evidence rows of eleven genes of the kept EBC Starship batch (368 curated Starbase Starships,
BGC Annotate's ``d_step2_bgc_annotate/evidence/*.tsv``), cut down to what decides each case of ``TestTransposableElementSignatures`` (T776):

* every InterProScan ``domain`` row of the gene (the Pfam, InterPro-integrated and other member matches reconciliation reads for a class);
* for the cases that need it, the gene's other rows of the annotator named in ``EXTRA``: the TF annotator's rows (``transcription_factors``),
  MEROPS's (``merops``) and the Starship captain's (``context_ingest``, ``starship_captain`` / ``starship_family_gene``).

Each row is the line of the kept table, unchanged (the cells of ``AnnotationEvidence.from_tsv_values``). ``kept`` is what the batch recorded for
the gene before T776 (``bgc_annotate.json``). Read-only on the batch; usage::

    python tests/fixtures/annotation/te_signatures/build_rows.py ~/funsuite-batch/starbase-curated-ebc-v0.2/results
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

csv.field_size_limit(10**9)
HERE = Path(__file__).resolve().parent

#: case name -> (sample, locus tag, why it is here)
CASES = {
    "pfam_addition": ("SSB000145.1", "SSB000145.1_g00590", "PF14214, the Helitron helicase-like domain: a Pfam family of the added table, the gene's only TE signature"),
    "pfam_peg10": ("SSB0005230.1", "SSB0005230.1_g00290", "PF30863, the PEG10/RTL1 protease domain"),
    "interpro_ncbifam": ("SSB000084.1", "SSB000084.1_g00470", "IPR047655 (Transposase IS630-like), matched by NCBIFAM, beside the Tc1-like DDE domain PF13358 / IPR038717"),
    "integrase_prosite": ("SSB0005204.1", "SSB0005204.1_g01460", "IPR001584 reached through a PROSITE profile, no Pfam rve"),
    "domesticated": ("SSB000322.1", "SSB000322.1_g01120", "IPR050863, the CENP-B family, beside PF03184"),
    "domesticated_and_tf": ("SSB002322.1", "SSB002322.1_g00820", "a CENP-B-like protein whose Psq DNA-binding domain (IPR007889) the TF annotator calls a tf at E3: regulation before T776"),
    "hat_zbed_like": ("SSB000533.1", "SSB000533.1_g00110", "a BED zinc finger (IPR003656) with the hAT dimerisation region PF05699 and the ZBED1 RNase-like domains: regulation before T776"),
    "peptidase_a11": ("SSB000322.1", "SSB000322.1_g01090", "a Pol polyprotein beta-barrel domain (PF22936) whose class was the MEROPS A11 Copia transposon endopeptidase: other_enzymatic before T776"),
    "starship_captain": ("SSB0005256.1", "SSB0005256.1_g00100", "a Starship captain (a starfish tyrosine recombinase call) that carries the CENP-B family: starship_machinery before and after T776"),
    "chromo_only": ("SSB000063.1", "SSB000063.1_g00500", "a chromo domain alone (IPR000953): ambiguous, excluded by the user's decision"),
    "brct_only": ("SSB0005306.1", "SSB0005306.1_g01570", "a BRCT domain alone (PF00533): ambiguous, excluded by the user's decision"),
    # T788 (the user, 2026-11-12: "include these two CCHC knuckle and RNase H signatures in TE classes"): the four signatures moved from excluded to te_specific
    "cchc_knuckle": ("SSB0005208.1", "SSB0005208.1_g00180", "the CCHC zinc knuckle alone (PF00098, IPR001878; the PROSITE profile PS50158, the SMART domain SM00343): unknown_conserved before T788"),
    "rnase_h_domain": ("SSB0005238.1", "SSB0005238.1_g00340", "the RNase H domain (PF00075, IPR002156) with PANTHER's RIBONUCLEASE H1 family PTHR10642 and the broad RNase H-like superfamily: unknown_conserved before T788"),
    "rnase_h_like_superfamily_only": ("SSB000322.1", "SSB000322.1_g00460", "the broad RNase H-like superfamily alone (IPR012337, IPR036397, SSF53098: an exonuclease 3'-5' domain-containing protein), no RNase H domain: stays what it was"),
    "rnase_hi_assigned_ko": ("SSB000536.1", "SSB000536.1_g01630", "the RNase H domain (PF00075, IPR002156) of a protein KofamScan assigns the KO K03469, ribonuclease HI: the cost of the T788 decision, a cellular-looking RNase H takes the class"),
    "abc_transporter_with_rnase_h_fragment": ("SSB0005255.1", "SSB0005255.1_g00190", "an ABC transporter (ABC_tran PF00005, ABC_membrane PF00664, TCDB 3.A.1) whose gene model also carries an RNase H domain (PF00075, IPR002156): the cost of the T788 decision, the TE class is listed before the transporter class"),
}
#: case -> {annotator: feature types to keep (None: all of them)}
EXTRA = {
    "domesticated_and_tf": {"transcription_factors": None},
    "hat_zbed_like": {"transcription_factors": None},
    "peptidase_a11": {"merops": None},
    "starship_captain": {"context_ingest": ("starship_captain", "starship_family_gene")},
    "rnase_hi_assigned_ko": {"kofamscan": ("kegg_ko",)},
    "abc_transporter_with_rnase_h_fragment": {"tcdb": None},
}


def main(root: Path) -> None:
    header: list[str] | None = None
    cases: dict[str, dict] = {}
    for name, (sample, tag, why) in CASES.items():
        ba = root / sample / "d_step2_bgc_annotate"
        report = json.loads((ba / "bgc_annotate.json").read_text(encoding="utf-8"))
        gene = next(g for g in report["genes"] if g["locus_tag"] == tag)
        wanted = {"interproscan_ingest": ("domain",), **{a: t for a, t in EXTRA.get(name, {}).items()}}
        rows = []
        for annotator, types in wanted.items():
            with (ba / "evidence" / f"{annotator}.tsv").open(encoding="utf-8", newline="") as handle:
                reader = csv.reader(handle, delimiter="\t")
                head = next(reader)
                header = header or head
                assert head == header, annotator
                ix = {column: i for i, column in enumerate(head)}
                for cells in reader:
                    if cells[ix["locus_tag"]] == tag and (types is None or cells[ix["feature_type"]] in types):
                        rows.append(cells)
        cases[name] = {
            "sample": sample,
            "locus_tag": tag,
            "why": why,
            "kept": {"role": gene["role"], "level": gene["level"], "protein_class": gene["protein_class"], "predicted_product": gene.get("predicted_product")},
            "rows": rows,
        }
    out = {
        "source": "the kept EBC batch ~/funsuite-batch/starbase-curated-ebc-v0.2 (368 curated Starbase Starships, BGC Annotate evidence tables), read-only; built by build_rows.py",
        "header": header,
        "cases": cases,
    }
    (HERE / "rows.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print({name: len(case["rows"]) for name, case in cases.items()})


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser())
