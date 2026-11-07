# T469 · Substrate selection follow-ups: an acid at the second module of a multi-gene line, and a per-domain fungal substrate reference

**Status:** done for part 2 (branch `t469-fungal-substrate-reference`, off `t454-structure-scope-core-scaffold`, this commit; the committed MIBiG 5.0rc1 substrate table and the combined reference verified on the installed tables, unit tests on synthetic entries; no RAIChU run on a genome, no live pipeline run); part 1 closed on the user's answer of 2026-11-07, board decision 84: the cluster's own curated entry gives its compounds, so the drawing stays as recorded, option (a)

**Feature:** Chemical Structure (A-domain substrate selection)

Python · effort S to M · follow-up of T453 (board decision 56, audit C25 / C29) · part 2 depends on the MIBiG 5.0 work of T437 / T444 only for the release it reads

## Why this card exists

T453 made the structure use the call a documented rule prefers (PARAS first while its vote fraction is at or above a provisional 0.60, then antiSMASH, Stachelhaus-NN, MASPR) and records `substrate_called` and `substrate_drawn` apart. Two things it could not finish with what is installed:

### 1. FmqA is called anthranilic acid but cannot be drawn with it (the card's acceptance criterion, "or the run records why not")

On Af293 BGC_045 PARAS calls FmqA (`AFUA_6G12080`, domain 1) `anthranilic acid` at 0.915, the published substrate. RAIChU draws an `acid` substrate (`anthranilic acid`, `2,3-dihydroxybenzoic acid`) only as the **first module** of a line and raises an `AssertionError` for any later one (measured with raichu 1.0.2: `['alanine', 'anthranilic acid', 'tryptophan', 'alanine']` fails, `['anthranilic acid', 'tryptophan', 'alanine']` draws the benzodiazepinedione-forming chain). FunSuite orders a locus's A domains by genome position, and FmqC (`AFUA_6G12050`, alanine) lies before FmqA, so FmqA's first module is module 2: the selection records `substrate_called` = anthranilic acid, `substrate_drawn` = Ala (Stachelhaus-NN) and the reason, and keeps the structure rather than losing it to a RAIChU error (`RaichuRunner.STARTER_ONLY_SUBSTRATES`, `map_substrate_at`).

The product the literature describes starts at the anthranilate module, so the true cause is that **gene order is not pathway order** in a multi-gene NRPS line. Options (for the user): (a) leave it (the record says why); (b) order the modules of a multi-gene line by a rule other than genome position (a core whose first A domain is called an acid, or the Stachelhaus / MIBiG-known starters, opens the line), which changes the collinearity assumption of the whole assembly and every route that rests on it; (c) ask RAIChU's authors whether an acid at a later module can be drawn as an N-acyl cap (an upstream matter: nothing is reimplemented here).

### 2. `implausible_for_taxon` rests on 211 fungal domains

The flag is derived from the fungal entries of the pinned references the decision names. Only the Stachelhaus table (`adomain_context_training_data.tsv`, 211 of its 2,293 domains have `Fungi` in the `kingdom` column) holds a substrate per domain in the form `funsuite setup` builds: MIBiG 4.0's `refhits` entries keep a protein's name, function and compounds and FunBGCs' keep a curated protein name and metabolite, no A-domain substrate. So `Orn` and `N5-hydroxyornithine` (fungal siderophore NRPSs) are met only in other taxa there and are marked, while anthranilic acid and the halogenated benzoates the audit names are named nowhere and carry no flag.

Read MIBiG's per-module `a_substrates` (and the entry's organism) of the fungal NRPS entries when `funsuite setup --tools refhits` builds the databases (the JSON bundle is already downloaded and pinned there), write them as one more pinned table beside `mibig.refs.tsv`, and let `substrate_selection.FungalSubstrateReference` read it beside the Stachelhaus rows (a new `builder_version`, so a rebuild is asked for once). The marker stays a review marker, never a veto.

## Acceptance
- Part 1: the user's choice recorded; if (b), Af293 BGC_045 is drawn with anthranilate at the head of the line and the other three assembled SMILES are compared.
- Part 2: `anthranilic acid` is `false` (met in a fungal MIBiG entry), `Orn` is `false`, a halogenated benzoate is `null` or `true` by what MIBiG records, the reference's counts are in `metadata.substrate_selection.taxon_reference`, and the dictionary names the source.

## Board review (2026-11-04)

Part 2's data now exists: T596/T601 installed MIBiG 5.0rc1 modules with A-domain substrates and `taxon.fungal` (`curated_bgc/records.py`), so read `curated_bgc` rather than the card's `refhits` plan. Part 1 is unchanged (T617 met the same RAIChU limit and kept a wildcard); the card's recommendation (a, leave it) still holds unless the user says otherwise.

## Outcome (2026-11-07)

**Part 1: not done, the user's decision.** Nothing changed: option (a) is what the code does (`RaichuRunner.STARTER_ONLY_SUBSTRATES`, `map_substrate_at`, the selection's reason), (b) reorders the
modules of a multi-gene line and changes the collinearity assumption of every route, (c) is a question to RAIChU's authors. T617 met the same RAIChU limit and kept a wildcard; the card's
recommendation (a) holds.

**Part 2: done, with a committed table in place of the card's `refhits` plan and of a `curated_bgc` read.**
- **Source.** The board review pointed at `curated_bgc` (T596/T601): `mibig_entries.jsonl` holds MIBiG 5.0rc1's modules with the A-domain substrates and the entry's `taxon.fungal`. The maintainer script
  `resources/chemical_structure/build_fungal_a_domain_substrates.py` reads it through the typed reader (`iter_mibig_entries`, `a_domain_substrates`) and writes
  `fungal_a_domain_substrates.tsv` (331 rows: 96 fungal and 235 other substrate names, one row per name and group with the entries, the A-domain records and, for fungal rows, the accessions) and
  `fungal_a_domain_substrates.record.json` (the table's sha256, MIBiG's release `5.0rc1 (pre-release)`, the archive's and the installed table's sha256, the counts and what was left out). Only
  **active** entries count (91 fungal and 453 other, 285 and 2,724 A-domain records); 13 retired and 1 pending fungal entries (27 and 4 others) name substrates and are counted in the record, not in the
  table (decision 68, D-C3).
- **Why committed and not read from the installation (the pre-flight question).** Reading the installed table at run time would make `curated_bgc` a pre-flight requirement of Chemical Structure on
  every path (CLI, web job, the Snakemake `onstart` gate, the `funsuite-raichu` interpreter). Its health check also verifies the KnownClusterBlast 5.0 build in the antiSMASH databases, the `refhits`
  databases and the NCBI Taxonomy (measured from the `funsuite-raichu` interpreter: 0.3 s and ready on this host's complete installation, and, on a tree without them, a failure naming the missing
  KnownClusterBlast 5.0 directory), and `setup --tools curated_bgc` makes about 1,700 PubChem requests: the import works in that interpreter, but a standalone `funsuite chemical-structure`
  on a host that installed the Stachelhaus table and RAIChU only would newly stop on three more installations for the sake of a review marker, so the committed table was preferred. So `required_tools_for_step("chemical_structure", ...)`
  is **unchanged**; the table is package data (names, counts and accessions, CC BY 4.0, `NOTICE` and `docs/third_party_licenses.md` list it, flagged for decision 13's review like the other
  5.0rc1-derived tables), pinned by the record's sha256 (the runtime refuses another table), and `build_fungal_a_domain_substrates.py --check` (and the `integration` test) compares it with today's installation.
- **Code.** `substrate_selection.py`: `read_fungal_substrate_table`, `FungalSubstrateReference.from_mibig_table` and `combined` (the counts add; `False` when a fungal entry of either source names the
  substrate; `record()` lists each source in `sources`); `chemical_structure.py` `_fungal_reference` builds the MIBiG reference always and adds the Stachelhaus rows when the runner is registered and
  readable, each source that could not be read being said in `metadata.substrate_selection.taxon_reference_note`. The marker stays a review marker: the order, the called and the drawn substrate are
  unchanged (a test compares the order with and without markers). The web words say "in the references" (`IMPLAUSIBLE_WORDS`).
- **Acceptance.** `anthranilic acid` is `false` (two fungal active entries), `Orn` / `ornithine` is `false` (two), `4-chlorobenzoic acid` and `2-chlorobenzoic acid` are `false` (one each), a
  dichlorobenzoate nobody records is `null`, `dHpg` and `Hpg` stay `true`; the counts of both sources are in `metadata.substrate_selection.taxon_reference` (`sources`) and the dictionary (§7.O, §7.O5) names
  the source. Measured on PARAS's 37 standard-model substrates (installed tables): Stachelhaus alone 20 `false`, 8 `true`, 9 `null`; combined 27 `false`, 10 `true`, 0 `null`; `lysine`, `ornithine` and
  `beta-alanine` were `true` and are `false`.
- **Left, in T733:** antiSMASH's short codes (`4clBza`) are another spelling than MIBiG's `4-chlorobenzoic acid` and stay `null` (251 of 282 codes name nothing, 206 of 282 long names do), and so do
  MIBiG's own typos. `N5-hydroxyornithine`, the fungal siderophore building block the card names, is still `true`: no fungal active entry writes it.
- **Verified (2026-11-07).** Unit tier from a clean worktree: 12,518 passed, 3 failed, 229 deselected (14 min); the three were the reader list of
  `tests/test_curated_bgc.py` (which lists every module that names `funsuite_bgc_np.curated_bgc`: it now lists the maintainer script, as a script no step runs) and the two Ctrl-C tests of
  `tests/test_starbase_batch.py` (known flakes under parallel load); all three pass alone (215 passed with `test_substrate_selection.py` and the new `test_fungal_substrate_reference.py`, 30 tests, 1 `integration`).
  `build_fungal_a_domain_substrates.py --check` against the installed `curated_bgc` tables (the `integration` test): the committed files are what the installation gives. `ruff check src workflow tests`: 0.
  `npm --prefix web test` 2,908 passed, 18 skipped, 0 failed; `npm --prefix web run build` ok (one constant of words changed: no browser render). Live check on the installed tables (no pipeline run, no RAIChU run):
  the combined reference over the real Stachelhaus table, the committed table, PARAS's 37 standard-model substrates and antiSMASH's 282 substrate names, and a predictor's `_select_substrates` on FmqA's real call set
  (`4clBza` null, `Ala` false, `anthranilic acid` false), an `Orn` call (false) and a `dHpg` call (true, with the warning).
- **Unverified:** a full Chemical Structure run on a genome (the card needs none: the marker changes no call and no drawing; a base-against-branch A/B of a record is the one place the markers differ, in
  `implausible_for_taxon` and `taxon_reference` only), and the web rendering of the changed words.

## Decided (the user, 2026-11-07, board decision 84)

The user's answer to part 1: "Fumiquinazoline F match a mibig or funBGCs entry? If yes, the chemical compound should be recovered from the curated database.
If not, leave it as it is."

Checked on 2026-11-07 against the installed curated tables (`third_party/curated_bgc`, read only): the Af293 fumiquinazoline locus is MIBiG's own entry
**BGC0000355** (*Aspergillus fumigatus* Af293, active, a donor; compounds fumiquinazoline A, C and D, each with MIBiG's structure in `compounds.tsv`), and the
crosswalk places FunBGCs' **FBGC00343** (5 genes, Af293) at the same locus (`same_locus`, 100 % identity). T737's measurement on the kept Af293 BGC Annotate tree
found that cluster's record S1 (own strain). With an S1 match the curated join (T602) makes the curated compounds the structure of record (`basis` `curated`), the
curated chemistry panel shows them first (T606), and the predicted chain is kept as the benchmark: the compound is recovered from the curated database, as the
user asks. Fumiquinazoline F itself (the FmqA product) is not one of the entry's compounds. So nothing is built for part 1: option (a), the record of why
anthranilic acid is not drawn at a later module, stands; option (b) (reordering a multi-gene NRPS line) is not built.
