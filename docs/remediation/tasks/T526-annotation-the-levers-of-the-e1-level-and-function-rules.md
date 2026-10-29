# T526 · Annotation: the levers of the E1 level and function rules (decision card for the user and the PI)

**Status:** todo (decision: four levers T468 left at the literal reading of board decision 61; each is one `TOOL_DEFAULTS["bgc_annotate"]` line and needs no rebuild and no new search, only a re-read of the kept DIAMOND tables)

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
