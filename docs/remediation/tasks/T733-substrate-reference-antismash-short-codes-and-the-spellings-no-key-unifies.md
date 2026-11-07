# T733 · `implausible_for_taxon`: antiSMASH's short substrate codes and the spellings no key unifies

**Status:** todo (split off T469 part 2, 2026-11-07)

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
