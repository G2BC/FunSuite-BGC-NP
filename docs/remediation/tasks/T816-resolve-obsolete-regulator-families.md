# T816 · BGC Annotate: the regulator-family list names valid accessions only, and an entry matches through its subfamilies

**Status:** done, not committed (branch `t816-resolve-obsolete-regulator-families`; on the final state the unit tier passes, 14,584 tests (the two Ctrl-C tests of `test_starbase_batch.py` fail when pytest runs in the background, which ignores SIGINT, and pass in the foreground), the `integration` twins of the list pass against the installed InterPro 110.0, `ruff check src workflow tests` is clean and the web suite passes unchanged, 4,802 with 18 skipped as before); the checks are in *Outcome*. The review the user asked for with it is card T817, whose 19 domains the user added the same day ("add them to the list").

**Feature:** BGC Annotate · the transcription-factor annotator and the PI's list of regulator families (BA-14, BA-47)

Python · effort M · depends on: T276, T331, T488, T779, T791 · spec: `docs/bgc_annotate.md` §15 item 15 and §6.3 item 3; `docs/tf_list_validation.md`

## The request

The user, 2026-11-20: "resolve obsolete regulator families and update PI list. for example: interpro IPR007087 is obsolete.
IPR013087 is valid with the subfamilies: https://www.ebi.ac.uk/interpro/entry/InterPro/IPR013087/"

And, the same day, on the three points the first build left open:

| question | the user's answer |
|---|---|
| Should any C2H2 subfamily be taken out? | "only transcription factors" |
| Should IPR012294 also match IPR012295 (TBP domain superfamily)? | "Yes" |
| Should the same subfamily rule apply to the other 18 list entries that have child entries? | "yes" |

## What was wrong

The PI's workbook (`TFs_user_list_20260928.xlsx`) names six InterPro accessions that InterPro no longer holds: IPR000005, IPR001808,
IPR004022, IPR007087, IPR008895 and IPR012294. The list (`resources/tf/tf_domains.tsv`) kept each as a row with `status` `deleted` and
matched through the entries its former member signatures are in now, so matching worked, but:

1. **The family was named by the obsolete accession** in every evidence row, gene summary (`subclass`), cluster summary (`tf_families`),
   export and page, and the web said "deleted from InterPro" beside it. In the kept runs (the 368 curated Starships and *Fusarium
   avenaceum* `GCA_012959155.1`) that is 472 of the 2,234 proteins with a regulator row: 471 of the C2H2 family, 1 of IPR012294.
2. **No subfamily was matched.** InterProScan names a match by the entry that integrates its signature, never by that entry's parent.
   19 InterPro entries of the list have 116 entries below them in InterPro 110.0's hierarchy; a protein whose only match is a signature
   of one of them was not found.

## What changed

- **The valid accession** (`build_tf_resources.py` `resolve_obsolete`): the InterPro 110.0 entry that integrates the most of the obsolete
  entry's former member signatures (a tie stops the build: a person decides), or the entry a person decided
  (`VALID_ACCESSION_DECISIONS`: IPR012295 for IPR012294, the user's "Yes"; its former signature SSF55945 is still matched). The row is
  written under it, in the workbook's place, with the PI's name, role and flags, and `replaces` names the workbook's accession.

  | workbook accession | valid accession | also matched through | subfamilies matched |
  |---|---|---|---|
  | IPR000005 | IPR018060, AraC-like, DNA binding HTH domain | IPR018062, IPR020449 | - |
  | IPR001808 | IPR012318, Crp-type HTH domain | IPR018335 | - |
  | IPR004022 | IPR018501, DDT domain | - | - |
  | IPR007087 | IPR013087, Zinc finger C2H2-type | IPR041697, PF13465 | 19 (9 left out) |
  | IPR008895 | IPR046757, Vps72/YL1, N-terminal | PTHR13275 | - |
  | IPR012294 | IPR012295, TBP domain superfamily (decided) | SSF55945 | - |

- **Subfamilies, for every InterPro entry of the list** (`subfamilies_of`): the entries below it in InterPro 110.0's
  `ParentChildTreeFile.txt` (pinned by size and sha256: the InterProScan install holds no hierarchy; `--interpro-tree`, else fetched once
  into `--cache`). 103 are matched on 19 rows (Fork head 24, bHLH 25, C2H2 19, homeodomain 5, CCCH 4, ..., the GATA family T779 added 2).
- **Only transcription factors** (`SUBFAMILIES_LEFT_OUT`, 13, each with its reason from InterPro's own description, read 2026-11-20):
  below IPR013087, IPR003604, IPR000690 and IPR013085 (Matrin/U1-C: RNA binding, splicing), IPR022755 (double-stranded RNA binding;
  its PF12171 stays the list's own `conditional` family), IPR034731 (the FOG cofactors' protein-interaction finger), IPR048414 (PRDM9)
  and IPR049009 (PRMT3), both enzymes, IPR059042 (the ubiquitin ligase ZNF598), IPR054177 (viral and archaeal proteins); below
  IPR011598, IPR056193, IPR028819, IPR028822 and IPR056194 (the nuclear receptor coactivators). Only the subfamilies of a `dbd` row were
  judged; those of a `coregulator` or `conditional` row take its role. `SUBFAMILIES_FUNCTION_NOT_STATED` names the five kept although
  InterPro states no function (IPR031514, IPR048403, IPR059009, IPR059095, IPR056560), so that the PI can take one out. The build stops on
  a table that does not fit the hierarchy.
- **The list** (`tf_domains.tsv`): two new columns, `replaces` and `subfamilies`; every row `current`; the issue `deleted` is
  `obsolete_resolved`, with `valid_accession_decided` and `subfamilies_left_out` where they apply. 208 rows as before, 163 families (164
  before: PF05920, the KN homeodomain, joins the homeodomain family, its entry IPR008422 being a subfamily).
- **The annotator** (`bgc_annotate/tf.py`): `TfListEntry.replaces` / `subfamilies` / `workbook_accession`, `CURRENT_STATUS` (the loader
  refuses any other status), a `tf_dbd_family` row's `list_entries` say `replaces` on a resolved entry, `TF_VERSION` 4. The family key is
  the valid accession with no change of the grouping code (a family is keyed by its first InterPro entry).
- **The family names** (`bgc_annotate/family_names.py`): a run's family is `current`; a family that a row written before names by an
  accession the list `replaces` is still `deleted` (its name the row's own), so a replay of kept rows and an older result stay truthful.
  The web is unchanged: `utils/familyNames.ts` still words `deleted` for such a result.
- **The product name**: the C2H2 key of `resources/naming/family_name_templates.yaml` is IPR013087 (version 1.0.1).
- **The workbook is not changed** (kept verbatim for provenance; the build still checks the pack's list against it, row for row).
- No download or setup step moves: `funsuite setup` need not be run again. The list's sha256 and `TF_VERSION` are in the annotator's cache
  key, so the next run of a kept tree reads the kept InterProScan run again and repeats the known-regulator DIAMOND search (seconds).

## Measured (read only, no tool run)

The annotator's rule rows, computed with `tf.read_run` and `tf.rule_rows` from each kept `interproscan.json` under the base code (main
`eda0da8e`) and under the branch, 369 runs:

| | proteins |
|---|---|
| with a regulator row: base, branch | 2,234, 2,236 |
| identical rows | 1,761 |
| differ only in the accession that names the family (IPR007087 to IPR013087; `replaces` for `status` `deleted`) | 470 |
| a merged or widened row: PF05920 joins the homeodomain family (1); a TBP protein, whose rows gain IPR012295's Gene3D signature and a TBP subfamily (1); a CCCH protein (1) | 3 |
| new: `SSB000343.1_g00370`, `SSB0005323.1_g00920` (PF26177 and PF26176 only, the subfamilies IPR059009 and IPR059095) | 2 |
| a call that changes on a protein that had one | 0 |

Reconciliation replayed on seven of the Starships with those rows swapped into the kept evidence tables (1,057 genes): 16 genes differ
only by `subclass` IPR007087 to IPR013087 and that accession in the summary sentence; the 2 new genes go from `unknown_conserved` and
"PF26176 domain-containing protein" (rung N6c) to `regulation`, E3, class `transcription_factor` and "C2H2-type zinc finger transcription
factor" (rung N4); the clusters' `tf_families` follow and the family-name record says IPR013087 `current` where it said IPR007087
`deleted`. `mine_tf_candidates.py`, run again on the new list, writes `tf_candidates_proposed.tsv` byte for byte as it was, and no
subfamily is in a recorded decision of `tf_candidate_decisions.tsv`; the three signature fixtures reproduce byte for byte.

One side effect: a regulator that carries two families records one of them as its `subclass`, the first by accession among the longest
ids. 2 of the 1,395 regulators of the kept runs carry the C2H2 family beside IPR007889 (the Psq-type HTH domain) and now record
IPR007889, because IPR007087 sorted before it and IPR013087 sorts after. `tf_families` lists both, before and after.

## Outcome

Tests: `tests/test_annotation_tf.py` (the list against the workbook through `replaces`; every row current and the loader's refusal of any
other status; the six rows and what each matches through; every entry below an entry of the list matched or left out with a reason, from
`interpro_110_resolution.tsv` and its `parent` column, with an `integration` twin against the installed catalogue; `resolve_obsolete` and
`subfamilies_of` on a small catalogue, decisions and refusals included, and on the release's state; the pinned hierarchy file and its
format; `validate` writing an obsolete row under its valid accession in the workbook's place; the validation document; a real protein
of `SSB000343.1` in the new fixture `signatures/interproscan.subfamilies.json` through `read_run` and through a whole BGC Annotate run:
`regulation`, E3, `subclass` IPR013087, the C2H2 product name, `tf_families`, the family-name record, the counts table; the same protein
without the subfamilies: no row; on InterProScan's own match shape, a left-out subfamily gives no call, INO2 and INO4 are the bHLH
family, the KN homeodomain joins its family, and the TBP fold is one `conditional` family named IPR012295), `tests/test_family_names.py`
(current under the valid accession, `deleted` for a replaced one with the row's name or none, nothing for an unknown one, the real
list), `tests/test_tf_candidates.py`.

Docs: `docs/tf_list_validation.md` (rewritten by the build: the resolution table, the decision, all 116 subfamilies with names, parents,
member signatures and verdict), `docs/bgc_annotate.md` §15 items 1, 2, 3, 11 and the new item 15, §6.3 item 3,
`docs/features_and_rules.md` BA-14 and BA-47, `docs/data_dictionary.md` §8.J2 and §8.P, `src/funsuite_bgc_np/resources/tf/README.md`,
the fixtures' README, `CHANGELOG.md`, `CLAUDE.md`.

Rebuild (the same inputs give the same bytes):

```bash
python src/funsuite_bgc_np/resources/tf/build_tf_resources.py \
    --pack ~/Downloads/funsuite_annotation_cards/resources/tf \
    --interproscan third_party/interproscan-6.0.3.0 \
    --cache <scratch>/tf_build_cache \
    --shelest-xml <Europe PMC full text of PMC5415576> \
    --reuse-known-regulators
```
