# A real InterProScan run and the rows of four annotators for the P450 annotator (T278)

Genuine data, trimmed, not hand-written approximations. It exists so that `p450`
(`src/funsuite_bgc_np/bgc_annotate/p450.py`, spec `docs/bgc_annotate.md` §22) is tested without `funsuite setup`,
InterProScan, MMseqs2 or the network on what the real tools answered for the P450s of a real genome.

## Files

| File | What it is |
| --- | --- |
| `interproscan/` | T316's InterProScan 6.0.3.0 run of the 177 BGC proteins of `NC_007199.1` (*A. fumigatus* Af293 chromosome 6, RefSeq `GCF_000002655.1`; InterPro 110.0, the free members and SignalP 6 from the user's licensed copy, `--goterms --pathways`), as `interproscan_ingest` assembled it in `bgc_annotate/interproscan/`, trimmed: `interproscan.json`, `interproscan.tsv`, `proteins.fasta` and the record `NC_007199.1_interproscan_run.json` |
| `rows.json` | by locus tag, the rows the annotators `reference_homology` (T270: `ref_hit` rows of rank <= 3 in each database), `eggnog_mapper` (T271: `kegg_ko` rows), `localization` (T275: DeepTMHMM2's `tm_topology` rows) and `catalytic_integrity` (T277: `integrity_status` rows) wrote for those proteins, unchanged, from the runner's cache of a run of the twelve default annotators on that tree (2026-10-21) |
| `panther_treegrafter_fixed.json` | by locus tag, the PANTHER matches of a real InterProScan 6.0.3.0 run with upstream's own fix of `bin/treegrafter.py` (commit 3c7942b of pull request #360, in no release; the file `funsuite setup` installs since card T343): PANTHER alone on the 177 BGC proteins of `NC_007199.1` (card T344, `-profile docker`, 649 s), the matches of the eight proteins below, the only run in which TreeGrafter assigns a subfamily (`model-ac` `PTHR<n>:SF<n>`, `graftPoint`, `ancestralNode`), each match as InterProScan wrote it |
| `trim_p450_fixture.py` | the script that wrote the three: `python tests/fixtures/annotation/p450/trim_p450_fixture.py <results>/NC_007199.1 <the fixed PANTHER run dir> tests/fixtures/annotation/p450` (the same input gives the same bytes; `panther_treegrafter_fixed.json` was rewritten alone by T344, from T344's run, the tree's cached rows having moved on since `rows.json` was made) |
| `controls.faa` | the gold set's housekeeping controls (T264): cyp51B E9QY26 v89 and erg5 Q4WK25 v121 of Af293, and cyp51A Q4WNT5 v146 (which the CYP51 control's query returned), each from UniSave at the version `resources/p450/housekeeping.yaml` pins, under its accession; and GliC (AFUA_6G09670) from the run above |
| `controls_rows.json` | the rows `reference_homology` and `eggnog_mapper` make for `controls.faa`: `funsuite refhits --fasta` against the full and the benchmark databases (`ref_hit` rows at identity >= 0.70 or of rank <= 2) and `funsuite eggnog --fasta` (`kegg_ko` rows), made into rows from the tools' own raw tables by the annotators' own functions (`refhits.hit_rows`, `eggnog.rows_from_run`), 2026-10-21 |
| `make_controls_rows.py` | the script that wrote `controls_rows.json` from those two runs' output directories (it reads the installed reference metadata and eggNOG labels) |

## What `interproscan/` keeps

Eight proteins (`KEEP` in the script) of the consolidated BGCs, with what the annotator finds on the real run:

- `AFUA_6G08460` (BGC_006): a P450 (Pfam PF00067 and PRINTS PR00385), PANTHER `PTHR24287`; no characterized
  reference at the P450 identity (spec P1: 0.70); one DeepTMHMM2 helix at 35-49;
- `AFUA_6G09670`, GliC (BGC_007, gliotoxin): a P450, PANTHER `PTHR24303` (`PTHR24303:SF31` fixed, at the node `AN0`); FunBGCs `PROT000625` (FBGC00058) at
  identity 1.0: a P450 of a characterized secondary-metabolite cluster;
- `AFUA_6G09730`, GliF (BGC_007): a P450 (PF00067 only), PANTHER `PTHR46206` (subfamily `PTHR46206:SF6` in the
  fixed run); FunBGCs at 0.996;
- `AFUA_6G09760` (BGC_007): a P450, PANTHER `PTHR24305` (`PTHR24305:SF162` fixed); MIBiG BGC0002162 (sesterfisheric
  acid) at 0.755;
- `AFUA_6G13940`, Pyr3 (BGC_009, pyripyropene): PANTHER `PTHR46206` (`PTHR46206:SF10` fixed); MIBiG BGC0000129 at 0.992;
- `AFUA_6G13945`, Pyr9 (BGC_009): PANTHER `PTHR46206` (`PTHR46206:SF3` fixed); MIBiG BGC0000129 at 1.0;
- `AFUA_6G09610` (the NRPS of BGC_007) and `AFUA_6G09630` (GliZ, a Zn2Cys6 regulator): no P450 match, no row (their PANTHER matches are in the fixed run too: `PTHR45527:SF12`, `PTHR31069:SF31`).

The fixed run places all six P450s, `AFUA_6G08460` too (`PTHR24287:SF5`); the tests also build the case TreeGrafter does
not place a P450 (the release's match for it, a family with no node). None of the eight has a P450-reductase partner domain and
none is a CYP51 or CYP61: those cases are tested on the controls' real rows (`controls_rows.json`: cyp51B and cyp51A
`CYP51`, erg5 `CYP61` by eggNOG's K09831 alone, its Swiss-Prot entry carrying no experimental evidence; cyp51A as close to
Rstn2, a cluster's self-resistance CYP51, as to *A. flavus* cyp51C) and, for the rest, on rows the tests build in the
contract's shape.

Of every kept result, only the matches the annotator reads: Pfam matches, matches of a signature InterPro integrates in
IPR001128 (Pfam PF00067, PRINTS PR00385) and PANTHER matches. Their GO and pathway cross-references are dropped; every
other value is InterProScan's. The TSV keeps the rows of the same proteins and signatures, unchanged; the record's
`proteome` and `results` are recomputed for the trimmed files with the product's own `interproscan.tsv_summary`, and its
absolute paths become `<path>/<last part>`. The tests serve this run through `tests/annotation_interproscan_testkit.py`,
which stands in for InterProScan's and `smips.pl`'s processes only.

## Licences

The InterProScan run: small analysis results of InterProScan (Apache-2.0) on the free members Pfam (CC0), PRINTS and
PANTHER (PANTHER's data: the terms of decision 32). The rows: FunSuite's (AGPL-3.0) rows of its annotators, which name
characterized references by accession and copy their metadata as T270's databases hold it: MIBiG (CC BY 4.0), MITE
(CC0 1.0), UniProtKB/Swiss-Prot (CC BY 4.0) and FunBGCs (MIT); eggNOG-mapper's KEGG ortholog ids (as T271 records them).
UniProt's statement, reproduced as its licence asks: "We have chosen to apply the Creative Commons Attribution 4.0
International (CC BY 4.0) License (https://creativecommons.org/licenses/by/4.0/) to all copyrightable parts of our
databases. All databases and documents in the UniProt FTP directory may be copied and redistributed freely, without
advance permission, provided that this copyright statement is reproduced with each copy."
