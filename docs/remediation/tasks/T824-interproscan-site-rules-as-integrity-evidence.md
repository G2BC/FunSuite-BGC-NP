# T824 · Integrity check: InterProScan's own site rules (PIRSR, SFLD) as a second source

**Status:** blocked (the check of what InterProScan 6 reports is done, below; the user chooses between the options before any code)

**Feature:** BGC Annotate · the integrity check (BA-9)

Python · effort M · depends on: T820, T822 item 5 · spec: `docs/bgc_annotate.md` §4.4, §16

## The request

T822 item 5, the user's answer of 2026-11-21 ("5 b"): read InterProScan's site rules as a second source of the catalytic-integrity verdict, after
checking what a match guarantees. This card starts with that check, as recommended.

## What InterProScan 6.0.3.0 reports (read in the installed pipeline, 2026-11-21)

**PIRSR** (`pipeline/modules/pirsr/main.nf`, `PARSE_PIRSR`, rules `data/pirsr/2025_05/sr_uru.json`, 1,957 rules). Each rule has one or more
*groups* of positions, each position a match state of the rule's model with a residue condition (`"condition": "K"`, patterns with `x` and
`(n)`). InterProScan searches the models (`hmmsearch -E 0.01`), and for each hit location tests every group: **a group's sites are reported only
when every position of the group meets its condition (`passCount == positions.size()`), and a location with no passing group is dropped, so the
whole match disappears.** Consequences:

- A PIRSR match in the output is **positive evidence**: at least one group of the rule holds its residues (each reported site carries its label,
  `ACT_SITE`, `BINDING`, `METAL`, `NP_BIND`, `MOD_RES` or `SITE`, its residue and position).
- A **lost** residue is invisible: the group, and when no group passes the match itself, is silently dropped. Absence cannot be told from "no
  hit", so PIRSR can never give `degraded`.
- A group may hold binding sites only (NAD binding), which says nothing of catalysis; the labels tell the groups apart.

**SFLD** (`pipeline/modules/sfld/main.nf`): the sites come from the external `sfld_postprocess --site-info`, and a match is kept whether or not it
carries sites. Not verified here: whether `sfld_postprocess` lists only the residues that match or every annotated position.

**Measured on the kept *Fusarium avenaceum* run (`GCA_012959155.1`):** 1,311 PIRSR locations, every one with sites (as the code implies); site
labels BINDING 544, ACT_SITE 412, METAL 169, NP_BIND 143, MOD_RES 81, SITE 29. SFLD: 46 locations, 28 without any site. Of the 167 enzyme genes
whose catalytic integrity is still `not_assessed` after T820-T822, 50 carry a PIRSR match and **21** a reported ACT_SITE or METAL group
(carbohydrate-active enzymes 9, peptidases 8, a PKS, a type III PKS, an SDR, a TCDB accessory factor).

## Options (the user's choice)

- **A. PIRSR as a positive-only source.** A gene with no verdict from FunSuite's rules and a reported PIRSR group holding an `ACT_SITE` or `METAL`
  site reads `competent` (kind `catalytic`), with the PIRSR rule, the group's sites and InterProScan's version as the evidence and a qualifier
  saying the source cannot report a loss. Never `degraded`, never over a verdict of FunSuite's own rules, no E2 effect (P16's E2 sources are keyed
  by Pfam). 21 genes of the measured run. Cost: the verdict becomes one-sided (a broken gene simply stays `not_assessed`), which the labels and
  the docs must say.
- **B. Re-test the PIRSR conditions in FunSuite** to also see the failing groups. Rejected in advance: it would reimplement InterProScan's
  `PARSE_PIRSR`, which the project's rules forbid (wrap the tool, never reimplement it).
- **C. Leave PIRSR and SFLD as cross-references** (today's behaviour: `upstream_sites` beside FunSuite's own sites).
- SFLD stays out under every option until `sfld_postprocess`'s site output is verified.

**Recommendation: A**, as a separate, labelled source (`verdict_source: pirsr`), shown and exported as such.
