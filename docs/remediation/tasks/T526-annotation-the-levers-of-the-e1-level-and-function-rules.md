# T526 · Annotation: the levers of the E1 level and function rules (decision card for the user and the PI)

**Status:** done (t526-e1-levers-decided, this commit; the four levers decided by the user on 2026-10-29 and applied: levers 1-3 are `TOOL_DEFAULTS` lines (one new, `ref_hit_ec_own_evidence_transfers`), lever 4 left as it is; policies 1.25.0, vocabulary 1.16.0; verified on the whole Af293 tree (1,066 genes) from the kept DIAMOND tables, no search, no rebuild: E1 77 to 73, ECs and reaction classes equal to those before T468; 10 of the 19 returning ECs rest on a best hit with no experimental evidence at all, decision card T533; gates: ruff 0, `pytest -m "not integration"` 7,679 passed, web tests 2,048 (2,030 passed, 18 skipped, 0 failed) and the web build ok; the pages were not rendered: only the E1 definition string of `annotationRecord.ts` and a comment of `bgc.ts` changed)

**Feature:** BGC Annotate (Step 2), `reference_homology` and reconciliation · found by T468 · effort S per lever once decided

## Why this card exists

T468 implemented board decision 61 as worded: E1 is the **level** (any experimental evidence of the function) and a reaction class, an EC number and a reference name are the **function** that transfers only from a shown activity. The Af293 A/B (whole tree, 1,066 genes; `docs/remediation/tasks/T468-*.md` Outcome) shows four places where the literal reading may not be what the user or the PI meant. None changes a role, a class, a flag or a name.

## Levers

1. **Do `localisation` and `other` claims give the level?** (`ref_hit_e1_claim_categories`, today all six categories, as the user listed them.) Four Af293 genes are E1 on a localisation claim alone: `AFUA_1G13210` (a permease), `AFUA_4G11240` (an NRPS, through the localisation of *S. cerevisiae* Lys2), `AFUA_5G14610` (a carboxypeptidase Y homologue), `AFUA_6G03580` (a prion-formation protein). The claim comes from UniProt's `SUBCELLULAR LOCATION` comments, which T270's whole-text reading did not count. Dropping `localisation` returns them to E3; three genes (`AFUA_2G17960`, `AFUA_3G01400`, `AFUA_5G04080`) have an E1 row whose only experimental category is `other` (not yet checked whether another reference keeps them E1).
2. **Does the REF family of the EC consensus need a shown activity?** (`ec_ref_require_shown_activity`, today `true`, the decision's "an EC number transfers only from a shown activity".) Cost on Af293: 19 genes lose an accepted EC that only the best Swiss-Prot hit supported beside eggNOG-mapper or HIT-EC (`AFUA_8G00540` psoA, `AFUA_5G02640` xanE, `AFUA_6G09680` gliM ... : the hit is the gene's own Swiss-Prot entry, whose EC rests on similarity); with `false` the ECs are exactly the base's and the rest of the decision stands.
3. **Does an EC with experimental evidence of its own transfer from an entry that claims no activity?** (`ec_experimental` through a description tag with `ECO:0000269`, the "EC whose own evidence is experimental" of the decision; T445 had said an EC alone is no activity.) It gives two reaction classes on Af293, `EC 7.-.-.-` for `AFUA_3G03440` and `EC 1.-.-.-` for `AFUA_5G00120`, both of one field. Restricting the clause to ECs on a `CATALYTIC ACTIVITY` line (which already make the entry an activity) removes them; it is a change in `refhits.reference_evidence`, not a number.
4. **MIBiG's methods are read per gene.** The reference records the union of the methods of the gene's functions, so a gene with an activity assay on one function and a knock-out on another counts as showing an activity. How many of the 122 experimental fungal MIBiG 5.0rc1 references have functions with different methods was not measured (a first scan of the JSON found none, its parser unverified); reading them per function needs the builder to record each function's methods (builder version 5, users re-run `funsuite setup --tools refhits`).

## Also for the PI

The verb and pattern lists of `function_sentence_patterns.yaml` are still `proposed` (T445): they decide which Swiss-Prot claims are an `activity`, hence which ECs and names transfer. Its yaml header still says that only an activity makes a reference `experimental`; correct it with the next change of the patterns (its sha256 is in every installed manifest).


## Decided

The user, 2026-10-29 (a functional version for a conference as soon as possible; change what affects results, no polish):

1. **Lever 1, "Drop localisation + other".** `ref_hit_e1_claim_categories` loses `localisation` and `other`: the E1 level needs an experimentally
   evidenced claim about the function (`activity`, `activity_hedged`, `pathway_membership`, `phenotype`).
2. **Lever 2, "Any experimental entry".** `ec_ref_require_shown_activity` becomes `false`: the REF family of the EC consensus proposes the ECs of the
   best Swiss-Prot Fungi hit again, as T474 built it, and the 19 Af293 ECs T468 withheld come back. **This is against the recommendation of this card**
   (the 19 ECs rest on the reference's similarity-based claims, not on a shown activity); it is recorded as decided.
3. **Lever 3, "Only CATALYTIC ACTIVITY".** An EC number transfers a reaction class only from an experimentally evidenced `CATALYTIC ACTIVITY` line (or an
   `activity` claim), never from a bare `EC=` description tag with `ECO:0000269`: the new switch `ref_hit_ec_own_evidence_transfers` is `false`.
4. **Lever 4, "Leave the union".** MIBiG's methods stay read as the union over a gene's functions; nothing was built (a per-function reading needs
   builder version 5 and a re-run of `funsuite setup --tools refhits`).

## Outcome

Applied through the reading of the cached rows (T468's reading key, `ReferenceHomology.reread`): the first `funsuite bgc-annotate` after the update re-reads each
cached chunk's kept `diamond_<db>.tsv` (3 chunks, 1,065 proteins on Af293, 81 s for the whole step with every other annotator from its cache); no database is
rebuilt, `funsuite setup` is not run again and DIAMOND is not run (`reference_homology: 3 cached chunk(s) ... re-read from their raw files, DIAMOND not run`).

- **Code.** `defaults.py`: `ref_hit_e1_claim_categories` is the four categories, `ec_ref_require_shown_activity` is `false`, new `ref_hit_ec_own_evidence_transfers`
  (`false`). `bgc_annotate/refhits.py`: `EvidenceRules.ec_own_evidence_transfers` (checked, in the reading key), `reference_evidence` lets an `ec_experimental`
  EC transfer only with it, and an E1 reference whose level rests on an EC tag says "an EC number of its name" in `function_withheld`. Policies 1.25.0
  (`annotation_policies.yaml`: header and the P1 and P17 words), vocabulary 1.16.0 (E1's definition no longer lists a localisation experiment;
  `web/src/utils/annotationRecord.ts` mirrors it). The level an EC description tag gives is unchanged (the decision named the transfer); one Af293 E1 reference row
  (`swissprot_fungi:P9WET1`, Preu7) rests on it and its gene (`AFUA_4G14560`) is E3 for another reason.
- **Docs.** `docs/bgc_annotate.md` (E1, P1, P17 and §17 item 14), `docs/data_dictionary.md`, `README.md`, `CLAUDE.md`.
- **Af293 A/B** (whole tree of `GCF_000002655.1`, 1,066 genes; base = main `6d5bba36` and branch both on copies of the T468 tree, whose kept DIAMOND tables
  both re-read; `$SCRATCH/T526/`): gene levels E1 77 to 73, E2 9 to 10, E3 943 to 946 (before T468: 31 / 15 / 983); `reaction_class` 27 to 25 genes;
  `ec` changes on 19 genes; **no role, class, flag, conflict (P1 6, P7 51, P8 16, P10 7, P17 2) or predicted product changes**; `function_withheld` 47 to 45 genes.
  - Lever 1: 30 reference rows of 27 genes leave E1 (26 on a localisation alone, 1 on a localisation and `other`, 3 on `other` alone). Four genes leave the
    level E1: `AFUA_1G13210` (permease), `AFUA_4G11240` (NRPS, through *S. cerevisiae* Lys2) and `AFUA_6G03580` (prion-formation protein) to E3, `AFUA_5G14610`
    (carboxypeptidase Y homologue) to E2 (its S10 family on a competent site). The three genes the card named for `other` (`AFUA_2G17960`, `AFUA_3G01400`,
    `AFUA_5G04080`) were E3 genes before (their E1 row did not make them E1) and stay E3: no gene is E1 on `other` alone.
  - Lever 2: the 19 genes that gain an accepted EC again: `AFUA_1G14990`, `2G01210`, `3G12740`, `3G12750`, `3G12920`, `4G00210`, `4G03230`, `4G11240`, `4G14530`,
    `4G14570`, `5G02640`, `5G12660`, `5G14870`, `6G08680`, `6G09540`, `6G09640`, `6G09680`, `7G00160`, `8G00540`. **`ec` of all 1,066 genes equals the tree
    from before T468.** Of the 19, nine have a best Swiss-Prot hit with experimental evidence of some kind (none of an activity) and ten have a best hit with
    **no experimental evidence at all** (`1G14990`, `2G01210`, `3G12750`, `3G12920`, `4G03230`, `4G11240`, `5G12660`, `6G08680`, `6G09540`, `7G00160`: a function
    transferred by similarity); a reading of "any experimental entry" that required the entry to have experimental evidence of some kind would not bring those
    ten back: decision card T533.
  - Lever 3: `AFUA_3G03440` (`EC 7.-.-.-`, MirD) and `AFUA_5G00120` (`EC 1.-.-.-`) have no reaction class again; with lever 2 `reaction_class` of all 1,066
    genes equals the tree from before T468 (25 genes). Their `function_withheld` now ends "... and an EC number of its name, not of an activity".
  - Lever 4: nothing built.
- **Gates.** `ruff check src workflow tests` 0; `pytest -m "not integration"` 7,679 passed (127 deselected); `npm --prefix web test` 2,048 tests, 2,030 passed, 18 skipped, 0 failed; `npm --prefix web run build` ok; no page was rendered. The three tests that pinned the
  defaults (`tests/test_annotation_tf.py`, two in `tests/test_pipeline_runner.py`) and three in `tests/test_refhits_claims.py` were updated, with new assertions
  for the localisation-only and `other`-only references, the EC tag, the switch and the reading key.

### Verify

```bash
python -m pytest tests/test_refhits_claims.py tests/test_annotation_refhits.py tests/test_ec_consensus.py tests/test_annotation_reconcile.py -q
funsuite bgc-annotate results/<sample> --annotators <the default list>   # re-reads the kept DIAMOND tables: no search, seconds
```
