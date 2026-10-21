# T331 · Annotation: the PI reviews the TF list's validation issues, the transposable-element families and the known regulators (decision card)

**Status:** todo (decided 2026-10-21, decisions 42 and 43: accept the six recommendations; question 6: the BGC-gene counts are enough)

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
