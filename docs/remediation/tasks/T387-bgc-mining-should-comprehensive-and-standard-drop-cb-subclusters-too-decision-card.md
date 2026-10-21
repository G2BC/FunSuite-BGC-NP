# T387 · BGC Mining: should the older antiSMASH profiles `comprehensive` and `standard` drop `--cb-subclusters` too? (decision card)

**Status:** todo (decision needed: keep `--cb-subclusters` in the two older profiles, or drop it as decision 43 dropped it from `full`)

**Feature:** BGC Mining (Step 1), antiSMASH

BGC Mining (Step 1) · effort S · depends on: T379 (stacked below) · spec: decisions 35 and 43, `docs/bgc_mining.md`
("antiSMASH: the `full` profile ...", the table of the 13 toggles)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, decisions 35 and 43 and the section named above.

## Why this card exists

Decision 43 (2026-10-21): "drop --tfbs from full and other options that are only related to bacteria." T379 read each
of antiSMASH 8.0.4's 13 analysis toggles in the installed package and its database tree, and left three out of `full`
because what they run on is bacterial only: `--cb-subclusters`, `--rre` and `--tfbs`. The decision names `full`, so
T379 left the older profiles alone. They stay selectable (decision 35), and two of them still pass one of the three:

| Profile | Toggles today | Bacterial-only toggle it passes |
|---|---|---|
| `full` (default) | 10 | none (T379) |
| `comprehensive` | 9: `--clusterhmmer --asf --cb-knownclusters --cb-subclusters --cb-general --pfam2go --smcog-trees --tigrfam --cc-mibig` | `--cb-subclusters` |
| `standard` | 8: `comprehensive` without `--cb-general` | `--cb-subclusters` |
| `minimal` | 0 | none |

What `--cb-subclusters` runs on (T379, read on 2026-10-21): one reference set shipped in the antiSMASH package,
`antismash/modules/clusterblast/data/sub/clusters.txt`, with 126 "subclusters responsible for synthesising precursors"
from 67 GenBank records. 51 records are MIBiG 4.0 entries of bacteria, matched by their proteins. NCBI names 15 of the
other 16 as bacterial records. The last, GY241466, is a patent sequence of the everninomicin cluster (Micromonospora).
None is fungal. On the 15 regions of Af293 chromosomes 5 and 6, SubClusterBlast ranked nothing.

## Options

- **A. Keep it (today's behaviour).** The older profiles stay what FunSuite ran before T258, which is why they were
  kept (decision 35). Nothing changes.
- **B. Drop `--cb-subclusters` from `comprehensive` and `standard` too.** Every profile then follows decision 43's
  rule. `comprehensive` would run 8 toggles and `standard` 7. A completed antiSMASH output is reused whatever its
  options, so only new samples change.
  Work: the `comprehensive`/`standard` branch of `mining.antismash_profile_flags`, its docstring, the `--annotation-profile`
  help (`cli.py`), `config/config.yaml`'s comment, `tests/test_mining.py`
  (`test_the_older_profiles_keep_their_toggles_and_write_the_strictness_too`), `README.md` and `docs/bgc_mining.md`.
  The `subclusters` switch of `antismash_profile_flags` / `run_antismash` would then change nothing in any profile, and
  could go.

## Recommendation

**A**, lightly. The older profiles exist so a user can rerun what FunSuite ran before. SubClusterBlast costs little
(it runs inside ClusterBlast's 59-69 s per chromosome) and found nothing on Af293. Choose B if every profile should
follow decision 43's rule.

## Outcome

(empty until the card is decided and run)
