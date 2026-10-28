# Swiss-Prot claim categories: whole entries and the validation sample (T445)

Real UniProtKB/Swiss-Prot text (release 2026_03, the fungal division file `uniprot_sprot_fungi.dat.gz`, sha256
`f48c375043e2fd0aeab3003ec23fe41c42b3f6a7d5fc00d091f62f6cff0c481f`, CC BY 4.0), the data behind
`src/funsuite_bgc_np/refhits_claims.py` and `src/funsuite_bgc_np/resources/refhits/function_sentence_patterns.yaml`
(board decision 56, plan section 7 "Q3", audit C05). `tests/test_refhits_claims.py` reads all of it.

| file | what it is |
| --- | --- |
| `entries.dat.gz` | twelve whole entries in the pinned file's own text, cut by `build_entries_fixture.py` (no time stamp in the gzip): 3SHD_NEUCR (inline attributions, an experimental `CATALYTIC ACTIVITY` with Rhea ids), GLIT_ASPFU (a cluster enzyme whose steps are named "oxidized by gliT"), GLIM_ASPFU (the pathway narrative of other enzymes: membership only), HELB3_ASPFU ("helB3-mediated oxidation"), GLIA_ASPFU (an efflux pump whose evidence is a knockout), CUFA_ASPFU and GLIZ_ASPFU (regulators with phenotype claims), MIRD_ASPFU (a transporter "involved in" an uptake), SCPY_MOLSC (an EC number with `ECO:0000269` and no activity claim), PEPS_ASPPH ("Removes ... from the C-terminal position"), ATR12_EMENI ("NRPS-like enzyme with an unusual domain architecture that converts ...") and ATO1_OMPOL (a hedged activity only) |
| `validation_sample.tsv` | 275 `FUNCTION` sentences with experimental evidence, drawn from the whole file by `build_validation_sample.py` (a hash of the seed 445, the accession and the sentence number, per stratum): 150 that the patterns call `activity` (the stratum the pass is judged on), 20 `activity_hedged`, 25 `pathway_membership`, 25 `phenotype`, 10 `localisation`, 30 `other` that hold a verb of the list (the possible misses) and 15 other `other`. Columns: the entry, the sentence, its evidence codes and how they were found, the entry's own names, the stratum, the category and pattern the patterns give, `annotator1_label`, `annotator2_label` and `notes` |
| `validation_sample.blind.tsv` | the same sentences in the same order with no stratum, category, pattern or label, and empty `annotator2_label` and `notes`: the sheet for a second annotator |
| `heldout_activity_check.tsv` | 60 further `activity` sentences (seed 446, none of them in the sample), read after the patterns were final: the precision the tuning did not see |

## What the annotators decide

One label per sentence, from `activity`, `activity_hedged`, `pathway_membership`, `phenotype`, `localisation`, `other`
(`rc.CATEGORIES`), for the protein of the entry (its own names are in the sheet):

- `activity`: the sentence makes the protein the **agent of a chemical transformation, of binding or of the transport of a
  substrate**. A regulator counts only with a DNA-binding or direct-control statement; a knockout phenotype is no activity.
  Steps that the entry narrates for **other** proteins are not the entry's activity.
- `activity_hedged`: an activity with a hedge ("probably", "may", "is proposed to") inside its own clause.
- `pathway_membership`: the protein belongs to a cluster, a pathway or a process ("part of the gene cluster that mediates ...",
  "involved in", "required for ...", "plays a role in ...").
- `phenotype`: what a deletion, a mutation or an overexpression does, or an effect on the organism (virulence, growth,
  resistance); `localisation`: where the protein is; `other`: everything else.

The pass of decision 56 is a precision of the label `activity` of 0.90 or more over the 150 sentences the patterns call
`activity`, read by two annotators.

## What is recorded so far

- `annotator1_label` is the **provisional** reading of the person who wrote the patterns, made blind (the sentence, the entry
  name and its own names, no category) for all but 5 sentences; 149 of the 150 `activity` sentences are activities (0.993), the
  one miss is ice nucleation (a phase transition: noted in `notes`). The patterns were tuned on two earlier draws of this
  sample, so this number is optimistic; `heldout_activity_check.tsv` is the check the tuning did not see (57 of 60, 0.95, with
  the patterns of its draw).
- `annotator2_label` is empty: **the second annotator and the PI have not read the sample**, so the decision's pass is not met.
  Approving the verb and pattern lists is the PI's (`curation_status: proposed` in the patterns file).

## Regenerating

```bash
python tests/fixtures/annotation/claims/build_validation_sample.py <uniprot_sprot_fungi.dat.gz> tests/fixtures/annotation/claims
python tests/fixtures/annotation/claims/build_entries_fixture.py <uniprot_sprot_fungi.dat.gz> tests/fixtures/annotation/claims/entries.dat.gz
```

A change of the patterns file moves the sentences whose category moved and nothing else; the labels are carried over by
(accession, sentence number) and `tests/test_refhits_claims.py` fails until the recorded categories are regenerated, so a
change is read before it is kept.

## Licence

UniProtKB/Swiss-Prot is CC BY 4.0 (The UniProt Consortium 2025, Nucleic Acids Res. 53:D609-D617,
doi:10.1093/nar/gkae1010); each entry keeps its own copyright lines (the entries file) and the sentences are quoted as UniProt
wrote them.
