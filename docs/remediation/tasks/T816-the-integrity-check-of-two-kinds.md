# T816 · BGC Annotate: the integrity check, catalytic for enzymes and domain for the others

**Status:** done (t816-integrity-check; Python unit tier 14,641 passed, 0 failed; ruff 0; Snakemake dry run green; web 4,846 passed, 0 failed, 18 skipped as before, build green; served app checked in a browser on the replayed *Fusarium avenaceum* and SSB002279.1 trees, light and dark, 1280 px; not done: a real `funsuite bgc-annotate` run, 390/320 px and keyboard checks)

**Feature:** BGC Annotate · the integrity check (BA-9), end to end: rules, annotator, reconciliation, exports, web, docs

Python + TypeScript · effort L · depends on: T277, T334, T365, T438, T534, T628 · spec: `docs/bgc_annotate.md` §4.4, §6.2 P16, §16;
rule BA-9 of `docs/features_and_rules.md`; data dictionary §8.B, §8.J, §8.K

## The request

The user, 2026-11-20, looking at the dashboard's donut: "a wide number of genes appear as Not assessed for Catalytic integrity. Why
they are not assessed? they could be assessed?" and then, on reading the answer:

> Let's rename the feature to integrity check (or other you can decide).
> - Catalytic integrity for enzymes
> - Domain integrity for others (regulators, starship machinery, etc.)
>
> for enzymes - Good candidates, if is it feasible, create rules to check integrity.
> for other genes, analyze if integrity of domains can be checked.
> review this feature from backend to frontend (end to end), including docs.

## What was wrong

Measured on the kept *Fusarium avenaceum* KA13 run (`GCA_012959155.1`, 1,685 cluster genes): 1,284 genes (76 %) read
`not_assessed`. Reconciliation gave that label to every gene with no `integrity_status` row unless its class was marked as
no enzyme family, so:

- **1,047 of the 1,284 had no protein class at all** (471 of them no InterProScan signature): nothing was known to check,
  and the label said "not assessed";
- **237 had an enzyme class and no rule on any of their domains** (18 rules on 28 Pfam models existed);
- 141 genes of a class that is no enzyme family read `not_applicable`, and the 34 regulators with a Zn2Cys6 verdict sat in a
  chart called "Catalytic integrity", although the rule checks the zinc ligands of a DNA-binding domain.

## What changed

1. **The feature is the integrity check, of two kinds** (vocabulary 1.27.0, policies 1.51.0). `GeneAnnotation.integrity_kind`:
   `catalytic` (an enzyme: the residues its catalysis needs) or `domain` (a protein that is no enzyme: the residues a binding
   domain needs, or the state of a Starship component). A rule names its kind (`integrity_kind` of `catalytic_rules.yaml`),
   every row carries it, a row that names none (the active-site finder's, an older row) is catalytic, and the gene takes the
   kind of the check that gave its label. Identifiers that results trees and installations record keep their names
   (the annotator and setup tool `catalytic_integrity`, `catalytic_rules.yaml`, `FUNSUITE_CATALYTIC_INTEGRITY_DIR`, the
   feature types `catalytic_site` and `integrity_status`): every kept tree still loads, and no host has to run setup again
   for a name.
2. **A gene with no verdict is labelled by its class.** An enzyme class: `not_assessed`, kind `catalytic`. A class that is no
   enzyme family: `not_assessed`, kind `domain` (it was `not_applicable`). No protein class: `not_applicable`, no kind (it was
   `not_assessed`). The label is decided from the gene's final class. P16 reads the class as before, so **no role, level,
   class, flag or conflict moves** (replay: 0 of 1,685 genes of the genome and 0 of 46 of a Starship).
3. **Starship machinery has a domain integrity.** The state Gene Prediction records for a Starship component (T628) is read
   as the verdict of its gene: `intact` `competent`, `truncated` `truncated_model`, `disrupted` `degraded` (which blocks E1
   as a lost residue does). A starfish call on a genome records no state and gives none.
4. **Nine more residue rules** (rules version 6: 27 rules on 38 Pfam models, 95 references), each written from a survey of
   the reviewed UniProtKB entries of its model: aldo-keto reductases (PF00248), GMC oxidoreductases (PF05199), the
   2-oxoglutarate-dependent oxygenases (PF03171, PF02668), polyprenyl synthases (PF00348), A1 aspartic peptidases (PF00026),
   DMATS prenyltransferases (PF11991), carrier domains (PF00550), condensation domains (PF00668) and adenylate-forming
   enzymes (PF00501). A residue is essential only where nearly every reviewed domain carries it; a residue that active
   members replace is recorded and not decisive (spec §16 item 10 has the numbers).
5. **A degraded domain no longer costs the E1 of a gene whose reference lacks the residue itself.** Each new rule lists the
   reviewed proteins its survey found without an essential residue (`members_without`, 52 accessions); a degraded row
   carries the list and P16 keeps the E1 of a gene whose characterized reference is on it, with the new flag
   `e1_degraded_as_reference`. Without it the new rules would have lowered one characterized synthetase of the kept run
   (its reference, NRPS5 of *F. graminearum*, has the same alanine in one adenylation domain) and, on *A. fumigatus*, the
   orthologues of XanB, IcsA and NRPS1.
6. **Exports:** `fs_integrity_kind` (GFF3, GenBank), the column `integrity_kind` (the annotated gene table and the final
   `genes.tsv`). A gene's summary sentence says "Catalytic integrity competent." or "Domain integrity degraded.".
7. **Web:** see the Outcome.

## Could the other genes be checked? (the analysis the user asked for)

Measured on the same run; "reviewed" is the reviewed UniProtKB entries of a Pfam model, searched with the model on 2026-11-20.

| Genes | What they carry | Can a domain check be written? |
|---|---|---|
| Regulators with a Zn2Cys6 domain (34 of 78) | PF00172 | **Done**: the existing rule, now of the kind `domain` |
| Regulators with a C2H2 finger (5) | PF00096, PF24537 | Sourced (YY1, P25490) and every one of 10,439 reviewed fingers that cover the four ligand states carries them, but a protein has several fingers and a gene's label is its most severe domain: 306 of 10,745 fingers align short, and one would label the array. **Needs the decision of T817** (best copy) |
| Regulators with only the fungal-specific TF domain (27) | PF04082, PF11951 | **No**: no residue of the domain is known to be essential, and 43 % of its matches cover under 70 % of the model in normal proteins |
| GATA, homeobox, Myb regulators (3) | PF00320, PF05920, PF00249 | GATA: none of 175 reviewed entries has a zinc site with experimental or structure evidence. The others were not surveyed (one gene each) |
| MFS transporters (68) | PF07690, PF00083 | **No residue rule**: nothing is shared by the superfamily. A completeness check is possible from the helix count the run already records (48 genes have 12 helices, 12 have 14, 2 have 13, 5 have 9 to 11, 1 has 17), but the floor is a decision and needs calibration: **T818** |
| ABC transporters (12) | PF00005 | Already checked (a catalytic rule: the ATPase). **A finding**: 10 of the 12 read `degraded` because one of their two nucleotide-binding domains is the degenerate one (Asp or Asn where the catalytic glutamate is), the documented asymmetry of full-size ABCC and ABCG transporters; 8 of 13 genes have one competent and one degraded domain. The label blocks E1 and E2 for them: **T817** |
| Other transporters (29) | amino acid permeases, mitochondrial carriers, channels | Not surveyed: one to six genes a family |
| Starship machinery (Starship inputs) | the six starfish families | **Done** from the component's state. The captain's own domain (PF11917) has no reviewed entry, so no residue of a captain can be cited |
| Any domain: is it complete? | every Pfam match | **Not as a generic rule**: 66 % of the (gene, model) pairs cover 90 % of their model and 13 % under 70 %, but the share under 70 % is 43 % for PF04082 and PF00107, 38 % for PF00135 and 32 % for PF01494: a floor without each model's measured extent would label whole families truncated |

Left out of the enzyme rules, with the measurement (the file's `left_out`): the catalytic zinc of the medium-chain
dehydrogenases (PF08240: 555 of 891 reviewed domains carry the ligands, the others are the zinc-free quinone and enoyl
reductases) and the generic methyltransferase models (PF08241, PF08242, PF13489: no M-CSA entry). The vanillyl-alcohol
oxidase and amine oxidase models were left out by T334 for the same reason.

## Review findings that are the user's decisions (not built here)

- **T817** A domain that occurs in several copies takes the label of its most severe copy: ABC transporters (above), C2H2
  arrays, the modules of a synthetase.
- **T818** The older eighteen rules have no `members_without` list; MIBiG, MITE and FunBGCs references (no UniProtKB
  accession) are never excused; the A1 peptidase rule could make family A01 an E2 source as S08, S09 and S10 are; the MFS
  helix count; InterProScan's own PIRSR and SFLD site rules as a second source (105 of the 237 enzyme genes without a
  verdict had a PIRSR or SFLD match).

## Outcome

**Verified.**

- `python -m pytest tests -m "not integration" -q`: 14,641 passed, 0 failed. `ruff check src workflow tests`: 0 findings. `snakemake -n` on the integration config: green.
- `npm --prefix web test`: 4,864 tests, 4,846 passed, 0 failed, 18 skipped (skipped before this card). `npm --prefix web run build`: green.
- The rules file rebuilt from the curation with `build_catalytic_rules.py` (every reference reads `competent` and, with an essential residue mutated, `degraded`); before the new rules it reproduced the old file byte for byte but for the new `integrity_kind` field.
- Replays of reconciliation, no tool run (scratch copies, the integrity rows made again from each tree's kept InterProScan run):

  | Run | Genes | Labels moved by the relabelling | Labels moved by the new rules | Level, role or class changes |
  |---|---|---|---|---|
  | *Fusarium avenaceum* `GCA_012959155.1` | 1,685 | 1,188 | 76 | 0 |
  | the kept batch of 368 Starships | 25,294 | 22,763 | 44 | 0 |

  On the batch, with the new rules, the genes of kind `domain` with a verdict are 1,149 `competent`, 476 `degraded` and 170 `truncated_model` (Zn2Cys6 regulators and Starship components together; before T816 none of them had a kind and the components had no verdict).
- 33 reports written before T816 (two kept trees and 31 of the batch) validate with the new models; their genes keep their labels and have no kind.
- The served app (branch code, the replayed copies): the genome dashboard draws "Catalytic integrity" (467 genes: 234 competent, 35 degraded, 31 truncated, 167 not assessed) and "Domain integrity" (176 genes: 33, 1, 1, 141), equal to the replay; the Starship's gene table says "Domain integrity: competent" for the captain and the NLR and "Domain integrity: degraded" for the disrupted MYB; dark mode checked; no sideways scroll at 1280 px.

**Web** (merged from `t816-web`): `integrity_kind` and the flag in `types/bgc.ts`; `utils/annotationRecord.ts` gives each gene's verdict a `kind` and a `title`; the drawer and both gene tables name the kind; the cluster card and the `Clusters` Annotation column say "Integrity check"; the dashboards' `integrityPanels` draw one donut per kind, or one "Integrity check" donut for a result that records no kind; About and Help updated. New `web/src/tests/integrityKinds.test.mjs` (41 tests, 20 mutants) over the real fixture.

**Not verified.** No real `funsuite bgc-annotate` run (the change was measured by replay on kept evidence); 390 and 320 px and the keyboard were not checked in a browser (the SSR render tests and source scans cover the components); the legacy single donut was checked in the tests on records with the kinds stripped, not on a served older tree.

**Operational.** After this merges every host runs `funsuite setup --tools catalytic_integrity` once: the installed `pfam_rules.hmm` holds the 28 old models, the rules name 38, and the pre-flight fails naming the missing ones until then.

**Left as it was, on purpose.** The Chemical Structure core table keeps "Catalytic integrity": it shows the core record's own active-site check (a catalytic check by definition), not a gene's verdict.
