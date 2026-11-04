# T469 · Substrate selection follow-ups: an acid at the second module of a multi-gene line, and a per-domain fungal substrate reference

**Status:** todo (split off T453 on 2026-10-28; two parts, each decidable apart; part 1 needs a decision)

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
