# T331 · Annotation: the PI reviews the TF list's validation issues, the transposable-element families and the known regulators (decision card)

**Status:** done (t331-tf-list-the-six-recommendations, <this commit>; decisions 42 and 43 applied: IPR012340 source `PI`, LovE's Q9Y7D3 added to the known regulators, the other points left as built and named; resources rebuilt with `build_tf_resources.py` from the PI's pack, the InterProScan 6.0.3.0 install and Shelest's full text; `tests/test_annotation_tf.py` 47 passed, unit tier 5,385 passed; NC_007199.1 A/B base against branch: no gene's role, level or flags change; `funsuite setup --tools tf_known_regulators` run only into a scratch root; open: curation_status of two resources and the redundant counts table, card T401)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T276 (stacked below) · decisions 38, 39 · related: decision card T316, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §5, P12 and §15,
`docs/tf_list_validation.md` and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 43)

- Question 6: **the BGC-gene counts are enough** (the recommendation). The TF family counts cover the BGC proteins InterProScan reads (decision 41); no genome-wide domain source is added.

## Decided (the user, 2026-10-21, decision 42)

- The sheet's answer A, "Accept the six recommendations", not B, "Wait for the PI". The sheet named the six as "IPR012294
  through SSF55945; IPR012340 as the PI's own addition; roles of 14 superfamilies; the TE family query; adding LovE (Q9Y7D3);
  genome-wide counts after InterProScan moved to BGC proteins." Read against the questions below:
  1. Keep matching IPR012294 through SSF55945 (`conditional`), as T276 built it.
  2. Keep IPR012340, with source "PI" (the PI's own addition).
  3. and 4. The 14 homologous-superfamily entries keep the roles decision 39 confirmed (the seven non-`conditional` ones of
     question 3 included), and `te_domains.tsv` stays as its recorded query built it: the sheet names both without a change, and
     no other recommendation is written for them in this card, the sheet or T276's pull request (#239).
  5. Add LovE, Q9Y7D3 (*A. terreus*), to `known_regulators.tsv`, with a citation (the card suggests the lovastatin cluster
     paper; the sheet names none). The rest of question 5 (every characterized ortholog or one organism per seed, the optional
     `funregulation` list) has no recommendation written and stays as built.
  6. **No recommendation is written** for the genome-wide counts (the card, the sheet and #239 name the question only). The
     answer does not decide it: the agent that runs this card asks before building a genome-wide count (or dropping the
     `interproscan_run` table); until then the BGC-gene table is what exists.
- Whether `te_domains.tsv` (`proposed`) and `known_regulators.tsv` (`auto`) become `confirmed` is not said by the sheet: the
  agent asks it with question 6. Once LovE is added, `funsuite setup --tools tf_known_regulators` rebuilds the database (the
  list's sha256 changes).

## Why this card exists

T276 built the transcription-factor annotator on the PI's list with the roles decision 39 confirmed, and wrote every
validation issue to `docs/tf_list_validation.md` (decision 39). Some choices T276 had to make to keep the list usable
are the PI's to confirm, and two resources it built are marked as not reviewed (`curation_status` `proposed` / `auto`).
Nothing below blocks the annotator: each answer changes a resource file (rebuilt by
`src/funsuite_bgc_np/resources/tf/build_tf_resources.py`) or a rule, and the cache key follows the files.

## The questions

1. **IPR012294** (Shelest 2017's "Transcription factor TFIID, C-terminal") was deleted in InterPro 35.0 and its only
   member, SUPERFAMILY SSF55945 ("TATA-box binding protein-like"), is integrated in no InterPro 110.0 entry. T276 matches
   the list entry through SSF55945 itself (`conditional`). Keep that, match it through the TBP-domain superfamily entry
   (IPR012295) instead, or drop the entry from the list?
2. **IPR012340** ("Nucleic acid-binding, OB-fold", `conditional`) is in the PI's Shelest sheet but not in Shelest 2017's
   Table 1, and the paper's text does not name it (its Table S9 could not be fetched). Is it the PI's own addition (keep,
   source "PI"), or an error?
3. **Homologous superfamilies kept as non-`conditional`** (the card's default would make them `conditional`; decision 39
   kept the proposed roles): IPR008917, IPR008967, IPR010919, IPR016032, IPR025659 (`dbd`) and IPR009044, IPR015988
   (`coregulator`). Keep, or make them `conditional`? (On Af293 chromosome 6 none of them matched a BGC gene.)
4. **`te_domains.tsv`** (147 Pfam 38.2 families of a recorded name query, less four exclusions; `proposed`): confirm the
   list, or name families to add or remove. It decides when a `te_confusable` DBD stops counting (measured: a Psq
   helix-turn-helix beside a Tc5 transposase DNA-binding domain on AFUA_6G09940, outside the BGCs).
5. **Known regulators** (`known_regulators.tsv`, 59 UniProtKB entries kept by a recorded rule, `auto`): **LovE has no
   entry** (its two Swiss-Prot entries carry no experimental FUNCTION evidence): add Q9Y7D3 (*A. terreus*) with a
   citation the PI chooses (e.g. the lovastatin cluster paper), or leave LovE out? Keep every characterized ortholog
   (14 LaeA, 14 VeA, 9 VelB ...), or one organism per seed? Add the optional lists the pack mentions (G2BC
   `funregulation`)?
6. **Genome-wide counts after T316.** The card asked for TF family counts "genome-wide". T276 counts every protein of
   the InterProScan run, which is genome-wide today; once decision card T316's choice is built (InterProScan on the
   proteins of the consolidated BGCs only, the user's decision of 2026-10-20) the run-wide table counts the BGC proteins
   only. Are genome-wide counts still wanted then (they would need a genome-wide domain source, e.g. antiSMASH's
   `--fullhmmer` Pfam rows, which T267 counts as `outside_scope` and does not ingest), or is the BGC-gene table enough?

## Files

`src/funsuite_bgc_np/resources/tf/build_tf_resources.py` (the deleted-entry table, the TE query, the selection rule and
any per-seed choice), the three tables it writes, `docs/tf_list_validation.md`, `docs/bgc_annotate.md` §15,
`tests/test_annotation_tf.py` (the counts it pins). For question 6 (genome-wide source): `src/funsuite_bgc_np/bgc_annotate/tf.py`.

Verify: `python src/funsuite_bgc_np/resources/tf/build_tf_resources.py --pack <pack>/resources/tf --interproscan
third_party/interproscan-6.0.3.0 --cache <scratch> --shelest-xml <PMC5415576 full text>`, then
`python -m pytest tests/test_annotation_tf.py -q` and `funsuite setup --tools tf_known_regulators` (the list's sha256
changes, so the installed database is rebuilt).

Commit: `chore(annotation): apply the PI's review of the TF list, the TE families and the known regulators`

## Outcome

Applied on `t331-tf-list-the-six-recommendations` (off `origin/main` `03395c26`), from the two `## Decided` sections. What each of the
six points became (the same table is the first section of `docs/tf_list_validation.md`):

| # | decided | done |
|---|---|---|
| 1 | keep IPR012294 matching SSF55945, `conditional` | nothing changed (written in the validation document) |
| 2 | IPR012340 is the PI's own addition, source "PI" | `tf_domains.tsv` row's `source` is `PI` (`PI_OWN_ADDITIONS` in the build script); `tf.SHEETS["PI"]` keeps it in the `(Shelest, 2017)` sheet of the counts tables, so their layout is unchanged; the evidence qualifier `list_entries[].list` says `PI` for a gene that matches it |
| 3 | keep the 14 superfamilies' roles, the seven non-`conditional` ones included | nothing changed (the document says "kept", no longer "flagged for the PI") |
| 4 | `te_domains.tsv` stays as the query built it | nothing changed; `curation_status` stays `proposed` because the sheet does not say it is confirmed (card T401) |
| 5 | add LovE, Q9Y7D3, with a citation | `REGULATOR_ADDITIONS` adds it: *A. terreus*, UniProt entry version 78, sequence version 1, 503 residues, sequence key pinned from UniSave, citation PMID:10334994 (Kennedy et al. 1999, Science 284:1368, the lovastatin cluster paper the entry's sequence comes from) and PMID:19781329 (Huang and Li 2009, Chin Med J 122:1800, the cloning of the regulatory gene lovE: "LovE protein is a GAL4-like transcriptional factor"), both references of the entry in UniProtKB, abstracts read in PubMed on 2026-10-22; that row is `confirmed`, the 59 rule rows stay `auto`; 60 kept, 33 left out. The rest of the question (one organism per seed, `funregulation`) has no recommendation: as built |
| 6 | the BGC-gene counts are enough | no genome-wide source added; the `interproscan_run` table is kept as built (dropping the now identical duplicate was not decided: card T401) |

Files: the build script (the two decisions as data, the document's wording), `tf_domains.tsv`, `known_regulators.tsv` (both rebuilt by the
script, not edited by hand; the rebuild changed only those two rows), `docs/tf_list_validation.md` (regenerated), `docs/bgc_annotate.md` §9 and
§15 (new item 9, the measurement), `README.md`, `docs/data_dictionary.md`, the resources' README and the fixture's README, `bgc_annotate/tf.py`
(`SHEETS`, docstring), `tf_known_regulators.py` (docstring), `tests/test_annotation_tf.py` (the pins moved from 59 to 60, IPR012340's source, LovE's
row, four builder tests with canned UniProt answers and six mutants), the fixture's DIAMOND table (regenerated against 60 entries: same three hits,
E-values a little larger).

The rebuild needed the PI's pack (`~/Downloads/funsuite_annotation_cards/resources/tf`), the InterProScan 6.0.3.0 install of the main checkout, the
UniProt answers T276 cached (copied to a scratch cache) and the Shelest 2017 full text (Europe PMC PMC5415576): all present. The new network
reads were UniSave for Q9Y7D3 and PubMed/UniProt for the two citations.

Measured, `NC_007199.1` (the cached tree of T334 completed with current code, then cloned for the branch; base = `origin/main`
with the 59-entry database, branch = this branch with the 60-entry one, same annotators, InterProScan and SMIPS replayed from T316's chunk):
the 39 TF rows on the same 13 genes are identical apart from evidence ids and `db_version` (which follow the list's sha256) and GliZ's E-value
(5.85e-293 to 5.95e-293: DIAMOND scales it with the database size); the role, level, class, flags, conflicts and summary of all 177 reconciled genes
are unchanged; both counts tables are byte-identical; LovE adds one DIAMOND hit (AFUA_6G12160, 40.5 % identity over 37 residues) below the
coverage threshold, so no `tf_known_ortholog` row. `funsuite setup --tools tf_known_regulators` (its bootstrap phase) was run into a scratch
asset root: 60 UniSave downloads, every sequence key as pinned, DIAMOND database built, `setup --check-only --tools tf_known_regulators` ready;
the installed database of an earlier list is refused (it names `funsuite setup --tools tf_known_regulators`), which is the rebuild the card
expects. Unverified: the full `funsuite setup` into `third_party/` (never run here), `eggnog_mapper` and `catalytic_integrity` in the A/B.
