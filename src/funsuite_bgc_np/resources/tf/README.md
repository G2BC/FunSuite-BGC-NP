# The transcription-factor resources of BGC Annotate (T276)

Package data of the annotator `transcription_factors` (`src/funsuite_bgc_np/bgc_annotate/tf.py`, spec
`docs/bgc_annotate.md` §15). Every file but the workbook and `te_signatures_added.tsv` is written by `build_tf_resources.py`; edit none of those by hand.

| File | What it holds |
| --- | --- |
| `TFs_user_list_20260928.xlsx` | the PI's list, kept verbatim for provenance (sheet `(Shelest, 2017)`: 80 InterPro entries, 79 of Shelest 2017's Table 1 and IPR012340, the PI's own addition; sheet `MycoCosm`: 109 Pfam families; the per-species columns `Species1`-`Species20`, all zero, are a count template). Never read at run time; the tests read it to check `tf_domains.tsv` against it, and the counts tables follow its layout |
| `tf_domains.tsv` | the list, one row per accession in the workbook's order, with the roles and the validation, then the four CDD and PANTHER signatures the user added (T779, below): 193 rows |
| `te_domains.tsv` | the transposable-element Pfam families a `te_confusable` DBD is discounted beside |
| `te_signatures_added.tsv` | the transposable-element signatures the user signed after `te_domains.tsv` (T776, 2026-11-11), read by reconciliation's TE classes only; **written by hand** from the installed InterProScan data, not by `build_tf_resources.py` (see below) |
| `known_regulators.tsv` | the UniProtKB entries of the known regulators, the ones kept (`selection` `included`) and the ones the rule left out, with the reason |
| `build_tf_resources.py` | the maintainer script that writes the three tables and `docs/tf_list_validation.md`; the user's decisions of cards T331, T401 and T779 are in it as data (`PI_OWN_ADDITIONS`, `REGULATOR_ADDITIONS`, `TE_STATUS`, `RULE_REGULATOR_STATUS`, `SIGNATURE_ADDITIONS`) |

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

**The four signatures added after the workbook (card T779, the user, 2026-11-11).** The last four rows are not in the PI's
workbook: CDD cd14688 and cd14686 (the bZIP domains), CDD cd12148 (the fungal transcription factor middle homology region, flag
`tf_specific_non_dbd`) and PANTHER PTHR47785 (the Zn(II)2Cys6 transcription factor family, flag `tf_specific_non_dbd`), all
`dbd`, `source` `PI`, `curation_status` `confirmed`, `db` `CDD` or `PANTHER`, `match_accessions` the accession itself (InterPro
110.0 integrates none of them in an entry). `SIGNATURE_ADDITIONS` of the script holds them as data; the script checks each against
InterPro 110.0's catalogue and the install's CDD 3.21 (`cddid.tbl`) and PANTHER 19.0 (the family's PAINT annotation and tree) and
stops on any difference. The F-box signature (CDD cd09917) is not in the list: the user removed it (it binds no DNA).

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
`domesticated` (1 row: IPR050863, "Centromere and Transposable Element-Derived Protein", the CENP-B family; `kind_basis` quotes
InterPro's words) or `excluded` (12 ambiguous signatures that host proteins share: chromo and chromo shadow, CCHC zinc knuckle, RNase H,
BRCT, the ZBED1 RNase-like domains, the PIF1-like helicase, Piwi; they match nothing and are recorded so the decision is data). A new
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

## Licences

The workbook is the PI's project data. Shelest 2017 (Front. Genet. 8:53, doi:10.3389/fgene.2017.00053) is CC BY
(Europe PMC's licence of PMC5415576 and the article's statement); 79 of the list's 80 InterPro entries are its Table 1 (IPR012340 is the PI's own).
The MycoCosm names are Pfam's own descriptions; Pfam is CC0 (Pfam 38.0 release notes). UniProtKB is CC BY 4.0; no
sequence is committed. The entry names and types of InterPro 110.0 in `tf_domains.tsv` are copied under InterPro's
terms, whose statement is reproduced here as they ask:

> InterPro - Integrated Resource Of Protein Domains And Functional Sites. Copyright (C) 2026 The InterPro Consortium.
> This manual and the accompanying database may be copied and redistributed freely, without advance permission, provided
> that this Copyright statement is reproduced with each copy.
