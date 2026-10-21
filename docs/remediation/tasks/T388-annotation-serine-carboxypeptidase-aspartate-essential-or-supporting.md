# T388 · Annotation: does the serine carboxypeptidase rule keep its aspartate essential? (a decision for the user)

**Status:** done (t388-pf00450-aspartate-supporting-and-cpy-reference, <this commit>; decision 44 option B: PF00450's aspartate is a supporting site and carboxypeptidase Y (P00729) the second, fungal reference; rules rebuilt with the InterProScan 6.0.3.0 install (model set unchanged, no setup rerun needed); tests 160/160 of the card's file (159 + the integration one against the real install), full non-integration suite 5200 passed, ruff 0; live A/B on a copy of T365's NC_007199.1 tree: AFUA_6G00310 stays PF00450:competent, no label, level, role or flag changes; unverified: Stennicke et al. 1996 (PMID 8679540, the Asp449 experiment) is not open access and was not read, the "minor effect" is read from Parzych et al. 2018 citing it)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T365 · helps: T279, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §4.4 and §16, and the
files listed under **Files**. The source rule of T277, T334 and T365 is binding: every residue is cited (an M-CSA entry, a
UniProtKB feature with experimental evidence, or a paper read in full text and quoted by PubMed id); a rule is active only
when every reference reads `competent` and each essential-residue mutant reads `degraded`.

## Decided (the user, 2026-10-21, decision 44)

- **Option B, as recommended**: the aspartate of `serine_carboxypeptidase_triad` becomes a **supporting** site (recorded on
  every domain, never decisive, as the acid of `alpha_beta_hydrolase_triad`), and **carboxypeptidase Y** (*S. cerevisiae*,
  UniProtKB P00729) becomes a second, fungal reference. A PF00450 domain is then `degraded` only without its serine or its
  histidine.
- The caveat stands and is written into the rule: the "minor effect" of mutating CPY's Asp449 is read from a citing paper
  (Parzych et al. 2018, PMID 29514932), not from Stennicke et al. 1996 (PMID 8679540, not open access).
- T334/T365's sourcing rule binds: CPY's Ser and His are sourced from read text, its Asp449 from Makino et al. 2019 (PMID
  31173671, CC BY, mature numbering D338) and Parzych et al. 2018; every quote relied on is in the rule.

## Why this card exists

T334 wrote `serine_carboxypeptidase_triad` on PF00450 (Peptidase_S10) with three **essential** sites, the Ser, Asp and His
of the catalytic triad, from one reference, serine carboxypeptidase II of wheat (UniProtKB P08819; the three residues are
active sites with ECO:0000269, PubMed 8636973; M-CSA M0005). An essential site makes a domain `degraded` when its residue
is lost (spec §4.4). T365 (card item 5) looked for a read source for the aspartate of yeast carboxypeptidase Y (CPY,
P00729: Asp338 of the mature chain, Asp449 of the precursor), which would make CPY a second, fungal reference, and read
two open full texts that name it (2026-10-21):

- Makino et al. 2019, FEBS Open Bio (PubMed 31173671, PMC6609556, CC BY 4.0): "The residues that form the catalytic
  triad, S146, H397, and D338, are all located within the core domain." (no experiment on D338);
- Parzych et al. 2018, Mol Biol Cell (PubMed 29514932, PMC5921575, CC BY-NC-SA 3.0): "In Prc1, these residues are at
  positions Ser257, Asp449, and His508 (Stennicke et al., 1996). Mutation of either Ser257 or His508 to alanine
  drastically reduces the activity of Prc1 (Bech and Breddam, 1989; Stennicke et al., 1996), whereas mutating Asp449 has
  only a minor effect (Stennicke et al., 1996)." The same paper finds, for the yeast vacuolar S10 enzyme Ybr139w (Atg42),
  that "Mutation of individual residues showed only a partial block in enzymatic activity" (in vivo complementation).

Stennicke et al. 1996 (PubMed 8679540, "Studies on the hydrolytic properties of (serine) carboxypeptidase Y",
Biochemistry) holds the experiment and is not open access; it was not read. If CPY's Asp449 mutant keeps most of its
activity, an essential aspartate makes a fungal S10 enzyme with a substituted aspartate read `degraded` although such an
enzyme can be active; and CPY cannot be a reference while its aspartate is an essential site (its mutant would have to
read `degraded`, which the read source contradicts). T365 left the rule as T334 wrote it and CPY in its `exceptions`.

On Af293 chromosome 6 the one PF00450 domain (AFUA_6G00310, BGC_001) has its Asp410: neither option changes its label
(`competent`), so the decision changes no measured result here.

## Options

- **A: keep the aspartate essential** (no change). CPY stays out of the references; the rule keeps one (plant) reference.
- **B (recommended, with the caveat that the "minor effect" is read from a citing paper, not from Stennicke et al.
  1996 itself): make the aspartate a supporting site** (recorded, never decisive, as the acid of
  `alpha_beta_hydrolase_triad`, Ollis et al. 1992) and add CPY (P00729) as a second, fungal reference: Ser257 (UniProtKB
  active site, ECO:0000269 PubMed 7727362), His508 (active site ECO:0000269 PubMed 2639680; H->A/R "Inactivates enzyme",
  ECO:0000269 PubMed 7904479) and Asp449 (Makino et al. 2019 above). Then a domain is `degraded` only without its serine
  or histidine.

## Task (once decided)

1. B: in `src/funsuite_bgc_np/resources/build_catalytic_rules.py` set the aspartate site of `serine_carboxypeptidase_triad`
   to supporting, add CPY as a reference with the sources above (the full texts are cited by PubMed id and PMCID), move
   CPY's text out of the rule's `exceptions`; run the build (`--interproscan` the InterProScan 6.0.3.0 install) and
   commit the regenerated `catalytic_rules.yaml` and fixture. A: set this card's status only.
2. Update `tests/test_annotation_catalytic.py` and `docs/bgc_annotate.md` §16 (the rule's row and the exceptions).
3. Measure on a copy of a cached NC_007199.1 tree (§16.8): the PF00450 label of AFUA_6G00310 and every gene whose
   integrity, role or level changes (none expected).

## Files

`src/funsuite_bgc_np/resources/build_catalytic_rules.py`, `src/funsuite_bgc_np/resources/catalytic_rules.yaml`,
`tests/fixtures/annotation/catalytic_integrity/` (regenerated by the build), `tests/test_annotation_catalytic.py`,
`docs/bgc_annotate.md` §16.

## Verify

```bash
python -m pytest tests/test_annotation_catalytic.py -q
python -m pytest -m "not integration" -q && ruff check src workflow tests
```

## Outcome

Done on `t388-pf00450-aspartate-supporting-and-cpy-reference` (base `f07e7c6`, T365's tip), 2026-10-21.

**How a supporting site is expressed.** T277's design already had the category: a site of a rule is `(id, label,
essential)` in the curation of `build_catalytic_rules.py`, `essential: false` in `catalytic_rules.yaml`
(`catalytic_rules.SiteRule.essential`). `catalytic.assess` reads only the essential sites for `degraded` and
`truncated_model` (`lost` and `not_covered` filter on `site.essential`), the build checks the mutant of essential sites
only, and the annotator writes a supporting site as a `catalytic_site` row with `essential: false` and in the label's
`sites`. `alpha_beta_hydrolase_triad`'s acid and `sdr_tyr_lys`'s serine were the two supporting sites before; the S10
aspartate is the third. No code change was needed: the curation's flag, CPY's reference and the regenerated files.

**What changed.**

- `build_catalytic_rules.py`: the aspartate site of `serine_carboxypeptidase_triad` is `False` (supporting); the rationale
  says why, with the quotes it rests on and the caveat; carboxypeptidase Y is the second reference (UniSave entry version
  238, sequence version 1, the precursor numbering: Ser257, Asp449, His508), with its sources: UniProtKB's active sites at
  257 (ECO:0000269 PMID 7727362), 449 (ECO:0000305, a curator inference, stated as such) and 508 (ECO:0000269 PMID
  2639680), the mutagenesis at 508 (H->A/R "Inactivates enzyme", ECO:0000269 PMID 7904479), the chain feature 112-532 (the
  papers' mature numbering is the entry's minus 111; PMID 7727362's abstract: "all 421 amino acids"), and four papers,
  each quoted: Parzych et al. 2018 (PMID 29514932, full text PMC5921575, CC BY-NC-SA 3.0: "In Prc1, these residues are at
  positions Ser257, Asp449, and His508 (Stennicke et al., 1996). Mutation of either Ser257 or His508 to alanine drastically
  reduces the activity of Prc1 (Bech and Breddam, 1989; Stennicke et al., 1996), whereas mutating Asp449 has only a minor
  effect (Stennicke et al., 1996)."), Makino et al. 2019 (PMID 31173671, full text PMC6609556, CC BY 4.0: "The residues
  that form the catalytic triad, S146, H397, and D338, are all located within the core domain."), Bech and Breddam 1989
  (PMID 2639680, abstract: His-397 "was exchanged with Ala and Arg by site-directed mutagenesis of the cloned PRC1 gene.
  The catalytic efficiency of the mutant enzymes were reduced by a factor of 2 X 10(4) and 7 X 10(2), respectively,
  confirming the key role of His-397 in catalysis.") and PMID 9685740 (abstract: "We conclude that the proton-relay system
  composed of Ser146 and His397 is the sole catalytic center of CPY, and that its destruction leads to complete
  inactivation."), plus the structure (PMID 7727362, abstract: "strained main-chain conformational angles for three active
  site residues (Ser 146, Gly 52, and Gly 53)"). CPY's text left the rule's `exceptions` (now empty). `RULES_VERSION` 3 -> 4,
  `READ_T388`.
- The build (`--interproscan` = the main checkout's `third_party/interproscan-6.0.3.0`, read only; T365's download cache
  copied to the scratchpad, so only P00729's UniSave text and JSON and one PubMed `esummary` were fetched, no identifier
  sent) wrote `catalytic_rules.yaml` (17 rules on 27 models, 58 references) and `references.faa` (+P00729);
  `pfam_rules.hmm.gz` came out byte-identical. CPY aligns to match states 7-420 of PF00450 (coverage 0.986), its three
  residues on states 144, 345 and 400 (wheat's), reads `competent`, and with Ser257 or His508 mutated `degraded`; the
  model's extent stays 1-420. A rebuild of the base (T365) code from the same cache reproduced its committed files byte
  for byte first.
- `tests/test_annotation_catalytic.py`: T365's test no longer says CPY is no reference; `test_what_t388_decided` pins the
  sites (the aspartate supporting), both references and their residues, CPY's experimental evidence (257 and 508 only),
  the quotes, the mature-numbering offset, the empty exceptions and, on both references, that an aspartate mutant (A or N)
  stays `competent` while a serine or histidine mutant is `degraded`; `test_the_serine_carboxypeptidase_aspartate_is_a_
  supporting_row` pins AFUA_6G00310's three rows (Asp410 `essential: false`) and its `competent` label. The parametrized
  per-reference tests now run on P00729 too.
- Docs: `docs/bgc_annotate.md` §16 (the sources read, 58 references, the rule's row, the exceptions sentence, §16.8 the
  measurement), the fixture's README, `NOTICE`, `docs/third_party_licenses.md` and `README.md` (58 reference sequences, the
  rule's wording).

**Measured** (a copy of T365's cached NC_007199.1 tree `T365/trees/rerun`; base = T365's code `f07e7c6`, branch = this
code on a copy of the base's output; T365's 27-model asset root; sandbox with no network; ~8 s a side):
the same 38 domains on 35 genes and 153 rows (115 `catalytic_site`, 38 `integrity_status`), the same labels (31
`competent`, 6 `truncated_model`, 1 `degraded`). AFUA_6G00310 (PF00450) stays `competent` (coverage 0.9667, Ser205,
Asp410, His489 present); its Asp410 row says `essential: false` and its label's `sites` list the aspartate as supporting;
its three site rows' `residues_source` name CPY's residues. Every catalytic row differs in `db_version` and `evidence_id`
(the rules' sha256), so the 35 genes' `evidence_ids` change (in the report and the genes export, its only differing
column); no gene's role, level, integrity or flag, no BGC record and
no `metadata.reconciliation` count changes (levels E1 15, E2 1, E3 156, E5 5); the p450 evidence file is byte-identical.
A cached re-run of the branch aligned nothing and wrote the same evidence table and exports byte for byte (the report
differs only in `created_at` and wall times). **Hosts need not rerun `funsuite setup --tools catalytic_integrity`**: the
model set and `pfam_rules.hmm.gz` are unchanged, the manifest's `rules_sha256` is informational, and the branch's
pre-flight passed on an install made for T365's rules.

**Not done / unverified.** Stennicke et al. 1996 (PMID 8679540), which holds the Asp449 experiment, is not open access
and was not read: the rule says so. The same paper (Parzych et al. 2018) finds for the yeast S10 enzyme Atg42/Ybr139w, in
vivo, that "Mutation of individual residues showed only a partial block in enzymatic activity" (its serine, aspartate and
histidine alike, a complementation readout); the rule keeps the serine and the histidine essential on the in vitro CPY
measurements above (decision 44), and this observation is recorded here only.
