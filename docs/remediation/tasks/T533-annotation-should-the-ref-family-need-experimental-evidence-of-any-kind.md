# T533 · Annotation: should the REF family of the EC consensus need experimental evidence of some kind? (decision card for the user)

**Status:** done (board review of 2026-11-04, decision 77: closed by decision 63, the switch `ec_ref_require_shown_activity` is False as T526 built it)

**Feature:** BGC Annotate (Step 2), EC consensus (P17) · found by T526

## Why this card exists

T526 (the user's answer "Any experimental entry" to lever 2 of the E1 levers) set `ec_ref_require_shown_activity` to `false`: the REF family of the EC
consensus proposes every EC of the best Swiss-Prot Fungi hit with both coverages >= 0.80, as T474 built it. The orchestrator's gloss of that answer was "the REF
family votes whenever the entry has experimental evidence of any kind", which is a third behaviour, not the switch: with the switch `false` the best hit votes
**whether or not its entry has experimental evidence at all**.

On the whole Af293 tree (1,066 genes) the 19 ECs that come back rest on nine best hits with experimental evidence of some kind (a pathway membership, a phenotype or
a localisation: none of an activity) and **ten best hits with no experimental evidence at all**: `AFUA_1G14990`, `AFUA_2G01210`, `AFUA_3G12750`, `AFUA_3G12920`,
`AFUA_4G03230`, `AFUA_4G11240`, `AFUA_5G12660`, `AFUA_6G08680`, `AFUA_6G09540`, `AFUA_7G00160` (an EC of the entry's own name, transferred by similarity). The ECs
are still accepted only when a second independent family (orthology or the learned predictor) proposes them.

## Options

- **A (as built by T526).** The REF family proposes every EC of the best Swiss-Prot hit. Same as before T468 and T474's rule; the ten ECs above stay.
- **B.** A new switch `ec_ref_require_experimental` (true): the REF family proposes the ECs of the best hit only when its `experimental` qualifier (the E1 level
  flag, any experimental evidence of the function) is true; the ten genes above lose the EC, the nine others keep it. One `TOOL_DEFAULTS` key read in
  `ec_consensus._reference_proposals` (the row already carries `experimental`), policies and vocabulary versions bump, no rebuild, no search.

## Do (once decided; B)

1. `defaults.py`, `reconcile.py` (`THRESHOLD_KEYS`, `SWITCH_CARDS`), `annotation_policies.yaml` P17 (`ref_requires_experimental`), `ec_consensus.py`; tests next to
   `tests/test_ec_consensus.py`; docs (spec P17 and §23.12, data dictionary, CLAUDE.md).
2. A/B on the cached Af293 tree (`$SCRATCH/T526/` recipe of T526): the ten genes lose the EC, nothing else moves.
