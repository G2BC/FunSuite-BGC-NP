# T733 · `implausible_for_taxon`: antiSMASH's short substrate codes and the spellings no key unifies

**Status:** partly done (t745-t457-t733-backend-small-batch, this commit): task 1 (the alias table) and the docs of task 3 are done and verified on the installed tables; task 2 (the list of MIBiG's spelling variants) is the PI's and is NOT built

**Feature:** Chemical Structure (A-domain substrate selection) · `substrate_selection.substrate_key`

Python · effort S to M · depends on: T469 (the MIBiG substrate table is committed) · no decision of the user is needed to start; the PI reviews the alias table

This file is self-contained. Board protocol as for every card (one worktree, one commit, no download at run time, numbers in `TOOL_DEFAULTS`, old reports load).

## Why this card exists

T469 part 2 gave `implausible_for_taxon` a second reference, the A-domain substrates of MIBiG 5.0rc1's active entries (`resources/chemical_structure/fungal_a_domain_substrates.tsv`).
The marker compares **spellings** through `substrate_key` (the abbreviations of `ABBREVIATIONS`, RAIChU's `SUBSTRATE_MAP`, else the case-folded text). MIBiG writes the full name
(`4-chlorobenzoic acid`); antiSMASH's NRPSPredictor writes its own short code (`4clBza`), which no key unifies with it. Measured on 2026-11-07 against the installed antiSMASH 8.0.4
(`antismash/modules/nrps_pks/name_mappings.py`, 282 `SubstrateName(long, short, norine)` entries) and the committed table plus the Stachelhaus table:

| spelling | substrates with a verdict (`true` / `false`) | substrates named nowhere (`null`) |
| --- | --- | --- |
| antiSMASH long name (`4-chlorobenzoic acid`) | 206 of 282 | 76 |
| antiSMASH short code (`4clBza`) | 31 of 282 | 251 |

The 31 are the amino acids RAIChU names (`Val`, `Orn`, `Pro` ...), `Aad`, `dHpg` and the other `ABBREVIATIONS`. Everything else antiSMASH can call (`Ant`, `Bza`, `2clBza`, `4clBza`,
`3S-ohPro`, `Hpea` ...) is `null` although MIBiG names the substrate: the marker is silent, never wrong, but it cannot flag or clear what antiSMASH calls, and antiSMASH is the headline
of every domain whose PARAS vote fraction is under 0.60.

## Task

1. **An alias table from the long name to antiSMASH's short code** (and NORINE abbreviation where antiSMASH has one), for the substrates the two references name. Options:
   (a) a committed resource written by a maintainer script from the installed antiSMASH's `name_mappings.py` read with `ast` (never imported: the root env cannot import antiSMASH), with
   the antiSMASH version, the file's sha256 and a unit test that keeps it equal; the pairs are antiSMASH's own (AGPL-3.0-or-later, the package's licence, so no licence issue, listed in
   `docs/third_party_licenses.md`); (b) the same pairs written by hand into `ABBREVIATIONS` (rejected: 282 entries typed from memory).
   Apply the alias in `substrate_key` as one more step before RAIChU's name and the spelling, so the Stachelhaus rows and PARAS's words keep their keys; refuse two different long names
   that share one short code.
2. **Spellings of the fungal MIBiG table** that no key unifies (`anthanillic acid` is MIBiG's own typo of `anthranilic acid`; `Ornithine` is handled by the case fold). The PI reviews a short
   list (`curation_status: proposed`); nothing is guessed by edit distance.
3. Re-run `build_fungal_a_domain_substrates.py --check` (the table does not change: aliases are applied when the reference is read) and measure the table above again; the dictionary §7.O5 and
   `docs/chemical_structure.md` guide §5 item 5 lose the sentence about the 251 unmatched codes.

## Verify

`python -m pytest -m "not integration" -q tests/test_substrate_selection.py tests/test_fungal_substrate_reference.py`, `ruff check src workflow tests`, and the coverage script of T469 (antiSMASH
short codes against the combined reference) before and after.

## Outcome (2026-11-07)

**Task 1, done.** `resources/chemical_structure/build_antismash_substrate_names.py` reads the installed antiSMASH 8.0.4's `antismash/modules/nrps_pks/name_mappings.py` (`$FUNSUITE_ANTISMASH_ENV`, read-only) with `ast.parse` and never imports it, and writes `antismash_substrate_names.tsv` (282 `SubstrateName(long, short, norine)` rows, antiSMASH's order, unchanged) and `antismash_substrate_names.record.json` (the table's sha256, antiSMASH's version, the source file's sha256 `ea68f20b...`, the counts) next to the MIBiG table; `--check` compares with today's installation (the `integration` test runs it). The runtime refuses a table whose sha256 or counts are not the record's. `substrate_selection.substrate_key` gained one step, **the last of the three before the bare spelling, not before RAIChU's name as the card sketched**: `ABBREVIATIONS`, RAIChU's name for the spelling, then (new) the long name antiSMASH gives a short code (or an unambiguous NORINE abbreviation: 43 of 133; the 10 shared by several substrates are listed in the record and left out, never guessed; 0 are shadowed), with the long name's own RAIChU name where RAIChU has one. A spelling the older steps already resolve therefore keeps its key and the Stachelhaus rows and PARAS's words are untouched (a test pins it); only a code that would have been its own key now meets the long name. Two long names with one short code, and a short code that is another substrate's long name, are refused (`antismash_alias_table`; none in 8.0.4: the 282 short codes are unique). `metadata.substrate_selection.taxon_reference` gains `name_aliases` (table, sha256, antiSMASH version, counts).

**Measured (task 3), installed tables (the committed MIBiG table and the Stachelhaus table of the main checkout), for the 282 substrates antiSMASH 8.0.4 can call.** By long name: 131 `true`, 75 `false`, 76 `null` before and after (no long name's verdict moved: 0 of 282). By short code: before 7 `true`, 24 `false`, **251 `null`**; after 131 `true`, 75 `false`, 76 `null`, that is the verdict of its long name for all 282 (206 with a verdict). `4clBza`, `2clBza`, `Ant`, `3S-ohPro`, `Hpea`, `Orn` and `Val` are `false`, `Bza` is `true` (counts 1 fungal, 1 other). The guide (`docs/chemical_structure.md` item 5), CLAUDE.md, the data dictionary (new §7.O6), `docs/third_party_licenses.md` and `NOTICE` say it; the sentence about the 251 unmatched codes is gone.

**Task 2, not built: the PI's.** MIBiG writes free text, and its variants of one name are not pairs antiSMASH knows (`anthanillic acid` is MIBiG's own typo of `anthranilic acid`; capitalisation is already handled by the case fold). A list of such variants needs the PI to review it (`curation_status: proposed`); nothing is guessed by edit distance. What the PI would be shown is the MIBiG substrate names of `fungal_a_domain_substrates.tsv` that are not an antiSMASH long name, short code or RAIChU name, which is a short list to read.

**Verified.** `tests/test_antismash_substrate_names.py` (35: the script over a synthetic `name_mappings.py`, the alias rules and their refusals, the committed table against its record, the key, the references, a damaged table; plus the `integration` check against the installed antiSMASH, run once and passing), the changed pin of `test_fungal_substrate_reference.py` (`4clBza` was `null`), 7 mutants of `substrate_selection.py` each fail a test; `ruff` 0. Not run: a Chemical Structure run on a genome (the key is a pure function; the orchestrator's catch of a damaged table is the same one that guards the MIBiG table).
