# The transcription-factor resources of BGC Annotate (T276)

Package data of the annotator `transcription_factors` (`src/funsuite_bgc_np/bgc_annotate/tf.py`, spec
`docs/bgc_annotate.md` §15). Every file but the workbook and `te_signatures_added.tsv` is written by `build_tf_resources.py`; edit none of those by hand.

| File | What it holds |
| --- | --- |
| `TFs_user_list_20260928.xlsx` | the PI's list, kept verbatim for provenance (sheet `(Shelest, 2017)`: 80 InterPro entries, 79 of Shelest 2017's Table 1 and IPR012340, the PI's own addition; sheet `MycoCosm`: 109 Pfam families; the per-species columns `Species1`-`Species20`, all zero, are a count template). Never read at run time; the tests read it to check `tf_domains.tsv` against it, and the counts tables follow its layout |
| `tf_domains.tsv` | the list, one row per accession in the workbook's order, with the roles and the validation, then the 19 InterPro entries, CDD and PANTHER signatures the user added (T779, below): 208 rows |
| `te_domains.tsv` | the transposable-element Pfam families a `te_confusable` DBD is discounted beside |
| `te_signatures_added.tsv` | the transposable-element signatures the user signed after `te_domains.tsv` (T776, 2026-11-11), read by reconciliation's TE classes only; **written by hand** from the installed InterProScan data, not by `build_tf_resources.py` (see below) |
| `known_regulators.tsv` | the UniProtKB entries of the known regulators, the ones kept (`selection` `included`) and the ones the rule left out, with the reason |
| `build_tf_resources.py` | the maintainer script that writes the three tables and `docs/tf_list_validation.md`; the user's decisions of cards T331, T401 and T779 are in it as data (`PI_OWN_ADDITIONS`, `REGULATOR_ADDITIONS`, `TE_STATUS`, `RULE_REGULATOR_STATUS`, `SIGNATURE_ADDITIONS`) |
| `mine_tf_candidates.py` | the maintainer script that PROPOSES the transcription-factor signatures the list lacks (T779, below); deterministic, no network |
| `tf_candidates_proposed.tsv` | its table: the proposals the user has not decided on (or deferred), `curation_status` `proposed`; **nothing reads it at run time** (a test says the list loader opens `tf_domains.tsv` and `te_domains.tsv` alone) |
| `tf_candidate_decisions.tsv` | what the user decided on each proposal (2026-11-11, "follow all recommendations": `accepted`, `rejected` or `deferred`, the group, the words, the date and the reason); read by `mine_tf_candidates.py` alone, so a run does not propose a decided candidate again |

## `tf_domains.tsv`

| Column | Meaning |
| --- | --- |
| `accession`, `db`, `source`, `name_user` | the PI's, verbatim from the annotation pack's `tf_domains.tsv` (made from the workbook; the build checks the two agree, accession, name and order), except the `source` of IPR012340: `PI` instead of `Shelest2017` (board decision 42, card T331 question 2: it is in the workbook's Shelest sheet but not in Shelest 2017's Table 1, nor named in the paper's text, so it is the PI's own addition, kept) |
| `tf_role_proposed`, `flags`, `rationale` | the pack's proposed role (`dbd` 86, `coregulator` 55, `conditional` 48), its flags (`bacterial_type`, `te_confusable`, `rna_binding`, `splicing`, `sm_enzyme_confusable`, `enzyme_fold`, `superfamily_suspected`, `name_confusable`, `chromatin`, `basal_machinery`, `signalling`, `tf_specific_non_dbd`) and one line of rationale |
| `tf_role`, `curation_status` | the role the annotator uses and `confirmed`: board decision 39 (the user, 2026-10-19) confirmed the roles as proposed |
| `interpro_release`, `pfam_release` | the releases validated against (InterPro 110.0 and Pfam 38.2, those of the InterProScan 6.0.3.0 install); a CDD or PANTHER signature has no `pfam_release`, and its member release (CDD 3.21, PANTHER 19.0; the rows T779 added) is in its `rationale` and in `docs/tf_list_validation.md` |
| `status`, `current_name`, `entry_type`, `integrated_in`, `pfam_clan` | `current` or `deleted`; the release's name (InterPro's `description`) and type; the InterPro entry a Pfam family is integrated in; the Pfam clan accession |
| `match_accessions` | what the annotator matches: the accession itself, or for a deleted InterPro entry the 110.0 entries that integrate its former signatures and those of its signatures no entry integrates |
| `issues` | the validation issues (`name_differs`, `homologous_superfamily`, `superfamily_role_kept_<role>`, `deleted`, `no_successor_entry`), each explained in `docs/tf_list_validation.md` |

**The 19 entries and signatures added after the workbook (card T779, the user, 2026-11-11).** The last 19 rows are not in the PI's
workbook, all `dbd`, `source` `PI`, `curation_status` `confirmed`, `match_accessions` the accession itself. `SIGNATURE_ADDITIONS` of the
script holds them as data; the script checks each against InterPro 110.0's catalogue (database, type, the entry it is integrated in) and,
for a CDD or PANTHER signature, the install's CDD 3.21 (`cddid.tbl`) and PANTHER 19.0 (the family's PAINT annotation and tree), and stops on
any difference. Four decisions: (1) the signatures InterPro has not integrated: CDD cd14688 and cd14686 (the bZIP domains), CDD cd12148
(the fungal transcription factor middle homology region) and PANTHER PTHR47785 (the Zn(II)2Cys6 transcription factor family), the last two with
the flag `tf_specific_non_dbd`; (2) group A of the mined proposals, twelve whole-protein transcription-factor families with the same
flag, treated like PTHR47785: IPR051059, IPR040167, IPR039355 and IPR050987, each followed by the PANTHER family it integrates (PTHR40626,
PTHR11037, PTHR10071, PTHR46910: `integrated_in` names the entry, so the two are one family on a protein) and PTHR37012, PTHR40618, PTHR37540
and PTHR23235, which no entry integrates; (3) group B, two DNA-binding homologous superfamilies, IPR036864 and IPR046347, with the flag
`superfamily_suspected` and the issues `homologous_superfamily` and `superfamily_role_kept_dbd` that the workbook's superfamily `dbd` entries
carry (their member signatures SSF57701, G3DSA:4.10.240.10 and SSF57959 are integrated in them in InterPro 110.0, so they have no row). The
(4) the AflR region, the InterPro entry IPR013700 ("Aflatoxin regulatory protein"; the Pfam family PF08493 is integrated in it, so only the entry
has a row), `dbd` with `tf_specific_non_dbd` like the middle homology region; it is not read as a fungal-specific domain of the Zn(2)Cys(6)
subtype (InterPro: a domain "found in the aflatoxin regulatory protein (AflR) and related fungal sequences"). The F-box signature (CDD cd09917)
is not in the list: the user removed it (it binds no DNA).

A role means (the pack's definitions): `dbd`, a sequence-specific DNA-binding or TF-specific domain, enough for a TF call;
`coregulator`, a co-activator or co-repressor, Mediator, chromatin, basal machinery or signalling domain; `conditional`,
a domain common outside TFs (six GNAT acetyltransferase families, a concanavalin A-like glycoside-hydrolase fold, JmjC,
FMN-binding folds: inside a BGC more likely tailoring enzymes), which never makes a protein a TF on its own.

## `te_domains.tsv` and `known_regulators.tsv`

`te_domains.tsv`: the Pfam 38.2 families whose description or identifier names a transposon, an integrase or a reverse
transcriptase, less four recorded exclusions (telomerase, the host's Ty1-transposition regulators, bacterial
conjugative-transposon accessory proteins, a nucleoporin motif); the query is in `build_tf_resources.py` and
`docs/tf_list_validation.md`. Board decision 42 (card T331 question 4) keeps the list as the query built it, and board
decision 48 (the user, 2026-10-22, card T401) takes that answer for the PI's confirmation: `curation_status` is
`confirmed` on every row (it was `proposed`). The reconciliation reads the same file (its Pfam accessions, for the
transposable-element class), so its sha256 is in the reconciliation version as well.

`te_signatures_added.tsv` (T776): the signatures `te_domains.tsv` misses, signed by the user on 2026-11-11 (the card's Q1 and Q2,
"follow recommendations"). It is kept apart from `te_domains.tsv` **on purpose**: the TF annotator reads that file for the `te_confusable`
discount, and this one only reconciliation's TE classes read, so the TF annotator's rows and cache keys do not move. One row for each
accession: `accession`, `db` (`Pfam` or `InterPro`), `name`, `description`, `entry_type`, `integrated_in` (the InterPro entry a Pfam
family is in), all read from the installed InterProScan 6.0.3.0 (`data/interpro/110.0/entries.json`, InterPro 110.0 and Pfam 38.2; an
`integration` test compares them with it), `kind`, `kind_basis`, the releases, `curation_status` (`confirmed`) and `reason` (the decision).
`kind` is `te_specific` (12 rows: PF03184, PF13358, PF05699, PF14214, PF25597, PF22936, PF30863, PF30901, PF16297, IPR038717, IPR047655 and
IPR001584, the last so that a gene that reaches the integrase catalytic core through a member other than Pfam `rve`, PF00665, is covered),
`te_fallback` (4 rows, the user's decisions of 2026-11-12: the CCHC zinc knuckle PF00098 / IPR001878 and the RNase H domain PF00075 / IPR002156, whose reason keeps the
exclusion of 2026-11-11 as history; they give the TE class only to a gene that has no other class and no confirmed E1 reference: the class map's `match.fallback`),
`domesticated` (1 row: IPR050863, "Centromere and Transposable Element-Derived Protein", the CENP-B family; `kind_basis` quotes
InterPro's words) or `excluded` (8 ambiguous signatures that host proteins share: chromo and chromo shadow, BRCT, the ZBED1 RNase-like domains, the
PIF1-like helicase, Piwi; they match nothing and are recorded so the decision is data; the broad RNase H-like, CCHC and polymerase superfamilies are in no table). A new
row is a decision of the PI, with its reason; the reader (`reconcile._te_signatures`) refuses a repeated accession, an unknown `kind`, a
`domesticated` row with no `kind_basis` and a Pfam family that `te_domains.tsv` already holds. The sha256 of the file is part of the
class map's checksum, so of the reconciliation version.

`known_regulators.tsv`: for each seed name of the annotation pack (AflR, AflS/AflJ, GliZ, LovE, Tri6, Tri10, Fum21,
LaeA, VeA, VelB, CreA, PacC, AreA), every reviewed UniProtKB/Swiss-Prot entry of Fungi with that gene name, kept when
its FUNCTION comment carries experimental evidence (ECO:0000269) and describes a regulator; the citation is the PubMed
ids of that evidence. A kept entry is pinned by accession, entry version, sequence version and sequence key (spec §1.5);
`funsuite setup --tools tf_known_regulators` downloads exactly those sequences (UniSave) and builds the DIAMOND
database. `curation_status` `auto`: chosen by the rule, not reviewed (decision 48, card T401: the PI never reviewed
them, so the 59 rows stay `auto`; the user kept them as built without confirming them). LovE has no entry the rule keeps (its FUNCTION
comment is a curator's inference, ECO:0000305): board decision 42 (card T331 question 5) adds its entry Q9Y7D3
(*Aspergillus terreus*) with the citation PMID:10334994 (the lovastatin cluster paper) and PMID:19781329 (the cloning of
the regulatory gene lovE) in `REGULATOR_ADDITIONS` of `build_tf_resources.py`; that row alone is `curation_status`
`confirmed`, with the decision as its `reason`. 60 entries are kept (59 by the rule) and 33 left out.

## Rebuilding

```bash
python src/funsuite_bgc_np/resources/tf/build_tf_resources.py \
    --pack <the annotation pack>/resources/tf \
    --interproscan third_party/interproscan-6.0.3.0 \
    --cache <scratch>/tf_build_cache \
    --shelest-xml <Europe PMC full text of PMC5415576>
```

It needs the network (UniProt REST, UniSave) and the installed InterProScan's `entries.json`, `pfam_a.dat`,
`funsuite_install.json` and CDD / PANTHER release directories; the same inputs give the same bytes. UniProt's entry versions
move on, so a rebuild from a fresh cache rewrites `known_regulators.tsv` with newer versions than the committed ones: when only
the domain list changed, add `--reuse-known-regulators`, which reads the committed `known_regulators.tsv`, asks UniProt nothing
and leaves the file untouched (the other outputs are then byte for byte what the inputs give). The InterPro history of the six deleted entries (the InterPro API and the release files
of InterPro 34.0, 35.0, 56.0 and 57.0) is written into the script with its sources.

## `tf_candidates_proposed.tsv` (proposals, T779)

The user asked (2026-11-11) for the signatures the list lacks that could give a gene the role `regulation`. `mine_tf_candidates.py`
reads the installed InterPro 110.0 (`entries.json`, `goterms.ipr.json`: InterPro2GO), the pinned Gene Ontology (`go-basic.obo`
through `funsuite_bgc_np.go_ontology`; `--go-dir` or `FUNSUITE_GO_DIR`), the list as it stands and, optionally (`--batch`), the kept
InterProScan runs and roles of a results folder of the Starbase batch (read only), and writes the table; the same inputs give the
same bytes. Left out: what the list already matches (an accession of the list, a `match_accessions` or `integrated_in` of a listed
entry, a signature integrated in one of them; the 19 entries and signatures of T779 included). Three tiers:

| Tier | What | Evidence |
| --- | --- | --- |
| 1 | an InterPro entry mapped to GO:0003700 "DNA-binding transcription factor activity" or a descendant, and the member signatures (Pfam, SMART, PROSITE, CDD, PANTHER families, SUPERFAMILY, Gene3D ...) integrated in it | the curated InterPro2GO mapping |
| 2 | an InterPro entry mapped both to DNA binding (GO:0003677 or a descendant) and to regulation of DNA-templated transcription (GO:0006355 or a descendant), not tier 1, and its members | the curated InterPro2GO mapping |
| 3 | a member signature of CDD, PANTHER, SUPERFAMILY, Gene3D or SMART that no InterPro entry integrates, seen on a gene of the batch, whose name states a DNA-binding transcription-factor domain | **a keyword** on the name (`TIER3_NAME`), no curated mapping |

The user decided on the first table on 2026-11-11 ("follow all recommendations"): **group A** (twelve whole-protein TF families) and **group B**
(the Zn(2)-C6 and bZIP superfamilies) joined the list; **group C** was rejected (the PROSITE conserved sites, and every protein-interaction,
RNA-binding or keyword-only domain, among them the BTB, CCHC, homeodomain-like, FHA, HIT/MYND and RING rows and the other tier 3 keyword rows);
**group D**, every row that moves no gene of the batch, was deferred to the whole-Starbase annotation; **group E**, the AflR region (IPR013700 and
its Pfam member PF08493), joined the list ("follow recommendations"). These are the 79 rows of
`tf_candidate_decisions.tsv`. A new run reads them: an `accepted` candidate is in the list (the script stops if it is not), a `rejected` one is
not in the table, a `deferred` one stays in it with `decision` `deferred` and its reason, and a candidate with no decision (a new one)
has `decision` empty: a proposal. The table now holds the nine deferred rows and no undecided one.

With `--batch` the table keeps the candidates carried by at least one batch gene (without it, every tier 1 and 2 candidate and no
tier 3 one). Columns: `accession`, `db`, `kind` (`interpro_entry` or `member_signature`), `name`, `entry_type`, `tier`,
`go_terms` (the terms that put it in the tier), `integrated_in` (a member's entry), `batch_genes`, `batch_genes_not_regulation`,
`roles_not_regulation` (their roles today), `genes_to_regulation_estimate` (the genes with the role `unknown_conserved` that no `dbd`
entry of the list, the 19 of T779 included, explains: what the candidate would move if accepted as `dbd`; the role precedence
of the class map is not replayed), `genes_with_te_family` (genes that also carry a transposable-element Pfam family of
`te_domains.tsv`), `co_listed_entries` (the listed entries on the same genes, three at most), `te_check` (`te_domains` or `name`:
a transposase, CENP-B, Psq, IS-element or integrase DNA-binding domain, which binds DNA and is not a TF; card T776 owns them),
`proposed_role` (`dbd`, `coregulator`, `conditional` or `not_tf`), `proposed_flags` (the list's vocabulary above), `rationale`,
`decision` and `decision_reason` (from the decisions table), `curation_status` (`proposed`), `method` (`funsuite-heuristic:tf-candidate-mining`), `rule_version`, `interpro_release`,
`go_release` and `batch` (the folder the genes were counted in). The role and flags are FunSuite's keyword rules
(`propose` in the script), to be read and overruled: a tier 1 entry is `dbd` (`conditional` for a homologous superfamily, with the
flag `superfamily_suspected`), a tier 2 or 3 one `conditional` (a tier 3 whose name says "transcription factor": `dbd`); a name that
says a bacterial-type regulator, RNA binding, splicing, chromatin or basal machinery keeps no `dbd`. Rows are sorted by
`genes_to_regulation_estimate`. Made with
`python src/funsuite_bgc_np/resources/tf/mine_tf_candidates.py --interproscan third_party/interproscan-6.0.3.0 --go-dir third_party/go --batch <results folder of the 368-Starship batch>`.
The unit test runs the script on excerpts of the real files (`tests/fixtures/annotation/transcription_factors/mining/`, README
there). A candidate joins the list only by a decision, through `SIGNATURE_ADDITIONS` of `build_tf_resources.py` and a row `accepted` in
`tf_candidate_decisions.tsv`.

## Licences

The workbook is the PI's project data. Shelest 2017 (Front. Genet. 8:53, doi:10.3389/fgene.2017.00053) is CC BY
(Europe PMC's licence of PMC5415576 and the article's statement); 79 of the list's 80 InterPro entries are its Table 1 (IPR012340 is the PI's own).
The MycoCosm names are Pfam's own descriptions; Pfam is CC0 (Pfam 38.0 release notes). UniProtKB is CC BY 4.0; no
sequence is committed. The entry names and types of InterPro 110.0 in `tf_domains.tsv` are copied under InterPro's
terms, whose statement is reproduced here as they ask:

> InterPro - Integrated Resource Of Protein Domains And Functional Sites. Copyright (C) 2026 The InterPro Consortium.
> This manual and the accompanying database may be copied and redistributed freely, without advance permission, provided
> that this Copyright statement is reproduced with each copy.
