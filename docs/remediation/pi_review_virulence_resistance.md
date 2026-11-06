# PI review: the two curated tables of the virulence and resistance submodule

**For the PI.** Eight questions, each with what the table says today, the evidence behind it, the options and a recommendation. Every answer
is a one- or two-field edit to a YAML file; the last question of each part is the sign-off that moves `curation_status` from `proposed` to
`reviewed`. Written 2026-11-05, after the submodule was built (board decisions 79, 80 and 81; pull request #494).

The two tables are:

| Table | What it does | Entries | Status |
| --- | --- | --- | --- |
| `src/funsuite_bgc_np/resources/virulence/virulence_families.yaml` | names the protein families that count as effector- or virulence-associated evidence, and at what strength | 23 families + one localisation-derived class | `proposed`, v1.0.0 |
| `src/funsuite_bgc_np/resources/resistance/self_resistance_targets.yaml` | interprets a duplicated-core-gene candidate: which target family it belongs to, and which compound and species document that configuration | 12 families, 14 cases | `proposed`, v1.0.0 |

**What rides on an answer.** In the virulence table a family's `class` fixes the strongest evidence level a gene can take from it, and
nothing else: `effector_specific` reaches **E2** when the protein is classically secreted, `virulence_associated` reaches **E3**, and
`context_only` is **E5**, recorded and informing no level. No entry of either table can set a gene's role, its protein class, its EC number
or its level on any other axis (board decision 79, D1: virulence is an axis beside the role). The resistance panel is weaker still: it only
names a candidate's family, never creates a candidate and never changes its level (E3).

---

## Part A · The virulence family table

### A1. MEROPS S08 at family level also flags the kexins

**Today.** One entry, `S08` (subtilisin-like serine peptidases), `virulence_associated`, both host tracks. Its evidence is the secreted
subtilisins (SUB) of dermatophytes (Jousson 2004; Monod 2008) and secreted proteases as the largest class of *Aspergillus fumigatus*
virulence determinants (Latgé 2019). The row records the MEROPS subfamily and identifier of the protein it matched, and carries the caveat
that the family id does not say the protein is secreted.

**The finding.** On the real *A. fumigatus* Af293 MEROPS output the only S08 protein is `AFUA_4G12970`, MEROPS `S08.070`, subfamily
**S08B**: the KEX2 processing protease, a housekeeping enzyme of the secretory pathway. It is not what the cited evidence covers. MEROPS
splits the family: **S08A** holds the subtilisins the papers are about, **S08B** the kexins.

**Options.** (a) keep S08 whole, with the subfamily on the row, as now; (b) **restrict the entry to S08A**; (c) keep S08 whole but demote it
to `context_only`.

**Recommendation: (b).** The evidence is about S08A, so the entry should be. It is one field in the entry (the MEROPS id it matches on), the
row already carries the subfamily, and a kexin then produces no virulence row at all rather than a row a reader must dismiss. (c) would lose
the dermatophyte and *Aspergillus* subtilisins, which are among the few family-level virulence signals that hold on the animal track.

### A2. HsbA (PF12296): the cited studies do not show virulence

**Today.** `virulence_associated` (E3), both tracks, 3,919 protein matches, with the caveat already written in.

**The evidence, as the entry records it.** Molnár 2026: three HsbA proteins of *Mucor lusitanicus* link surface hydrophobicity to
development and host interaction, and **a deletion raised virulence** in an insect model. Lu 2026: BbHsbA of *Beauveria bassiana* modulates
cuticle penetration and, **overexpressed, lowers virulence**. Both conclude the proteins act on development and surface properties rather
than as classical virulence determinants.

**Options.** (a) keep `virulence_associated`; (b) **demote to `context_only`**; (c) drop the entry.

**Recommendation: (b).** Two studies in which the phenotype moves the wrong way do not support a virulence association at E3. As
`context_only` the family is still shown to a reader (a hydrophobic-surface protein is worth knowing about) and informs no level. (c) loses
information for no gain.

### A3. KP4 (PF09044): the documented activity is antifungal, not host virulence

**Today.** `effector_specific` (so **E2** with classical secretion), both tracks, 916 matches, with the caveat written in.

**The evidence, as the entry records it.** de Guillen 2025: *Zymoseptoria tritici* proteins structurally related to the *Ustilago maydis*
virus KP4 and KP6 killer proteins, defining extended KP4 and KP6 families in fungi; the study reports that they **inhibit fungal growth and
do not induce wheat leaf necrosis**. Gage 2001: the KP4 killer toxin blocks calcium uptake in the *target fungus*.

**Options.** (a) keep `effector_specific`; (b) **demote to `virulence_associated`** (E3 at most); (c) `context_only`.

**Recommendation: (b).** These are secreted effector-like proteins, so the family is not mere context, but their documented target is
another fungus, not the host. At E2 the pipeline would call a KP4 protein an effector candidate on the strength of fungal antagonism; at E3
it reports a virulence-associated family, which is what the papers support.

### A4. CVNH (PF08881): no deletion phenotype

**Today.** `virulence_associated` (E3), both tracks, 4,521 matches, with the caveat written in.

**The evidence, as the entry records it.** Koharudin 2011 and 2015: a CVNH-LysM lectin of *Magnaporthe oryzae* is expressed during plant
infection, sits in the appressorium, and binds chitin fragments; its function is *associated with* protecting the fungus from the host immune
response. No gene-deletion virulence phenotype is reported.

**Options.** (a) keep `virulence_associated`; (b) **demote to `context_only`**; (c) drop the entry.

**Recommendation: (b).** Expression, localisation and binding are good reasons to show the family and poor reasons to call it virulence
evidence at E3. If a deletion phenotype is published later the entry moves back with its reference.

### A5. Review of the remaining 19 entries, and on the animal-track GPI class

**Today.** `curation_status: proposed` for the whole table. The entries not questioned above are the ToxA, MAX, AvrLm4-7, AvrL567-A, ToxB,
NPP1-like, Hce2, the two secreted LysM effector families, CFEM, cerato-platanin, Egh16-like, NPP1, the two hydrophobin families, the three
`context_only` families (bare LysM, chitin-binding, NUDIX), MEROPS M36 (fungalysins), and `gpi_anchored_cell_wall`, which is read from the
localisation annotator's own rows on the animal track rather than from a family.

Two of them are worth a second look while you are in the file, both already carrying caveats: **MAX** (PF23364) has **5** Pfam matches
against 77 validated orthogroups in *Pyricularia oryzae* alone, so the entry cannot assign the family and is kept for the matches Pfam does
make; and **CFEM** (PF05730) has 14,313 matches, many of them membrane proteins with structural roles, which is why it is
`virulence_associated` rather than `effector_specific`.

**Options.** (a) mark it reviewed as it stands, with A1–A4 applied; (b) mark it reviewed with further changes you name; (c) leave it `proposed`. The submodule runs either
way: the loader accepts `proposed` or `reviewed` and records which of the two the rows were made under, so a `proposed` table still produces
rows, unlike the reference-name table (`resources/refhits/reference_name_to_class.tsv`), where an unsigned row gives no class.

**Recommendation: (a).** The table's job is to be conservative and legible, and every entry carries a reference and a caveat. Marking it reviewed
records that the classes are yours, and every row then says so.

---

## Part B · The self-resistance target panel

### B1. The two evidence types in one panel

**Today.** 14 cases over 12 families: **7** `experimental_self_resistance` (the paper shows the cluster copy confers resistance) and **7**
`inferred_from_cluster_content` (the paper shows a target-family copy inside the cluster and the compound's target is that family, without a
resistance assay). Every case carries its evidence type on the row, and a match never changes a candidate's level.

**Options.** (a) **keep both types in the panel**, each labelled; (b) keep only the experimental cases in the panel and move the inferred
ones to a separate list the output names differently.

**Recommendation: (a).** The panel interprets and never strengthens, the evidence type travels with every row, and the inferred cases are
exactly the configurations a reader wants named (a CYP51 copy inside a cluster means something whether or not an assay exists). (b) would
halve the panel's usefulness for no change in what the pipeline claims.

### B2. Three families excluded only because a full text could not be read

**Today.** Seven families are listed under `not_in_panel`, each with its reason. Four are sound exclusions on the evidence: **β-tubulin**
(the documented fungal case runs the other way, tolerance in *Rhizopus microsporus*), **acetyl-CoA carboxylase** (the cluster-encoded copy is
bacterial, andrimid), **HDAC** (the six genes of the depudecin cluster hold no HDAC), and **prolyl-tRNA synthetase** (no fungal pair
documented). A fifth, self-protection without a duplicated target (GliT for gliotoxin, TRI101 for trichothecenes, the CFP and SirA
exporters), is out of scope for a *target* panel by construction.

Three were excluded because the primary text was not accessible to the agent that built the table:

| Family | Compound(s) | Why it is out today |
| --- | --- | --- |
| Succinate dehydrogenase (SDH) | harzianopyridone, atpenin B | named as a pair in the review (Bat-Erdene 2020; Kong 2026); neither abstract states a cluster-encoded SDH copy |
| Acetolactate synthase (ALS) homologues | harzianic acid, chlorflavonin | Chan 2025 names ALS homologues in both clusters; the primary papers were not read |
| Squalene synthase | squalestatin S1 | Bonsch 2016's abstract does not mention a target copy and the full text was not accessible |

**Options.** (a) **read the three primary papers and admit the cases the full text supports**, with the evidence type each earns; (b) leave
them out until someone needs them; (c) admit them now as `inferred_from_cluster_content` on the review's say-so.

**Recommendation: (a), for SDH and the two ALS cases first.** They are the likeliest true pairs of the three, and SDH matters twice over: it
is both a documented self-resistance target family and one of the clinical antifungal-resistance marker families, so having it in the panel
makes the measurement of their separation (T696, measurement 5) meaningful. (c) is the one option to avoid: the build script refuses an entry
whose cited reference does not support it, and it should stay that way.

### B3. Is an InterPro family entry enough to assign a target family?

**Today.** A candidate's protein is matched to a panel family by the **InterPro family entries** the panel names, read from the InterProScan
rows the run already has, never by a Pfam domain alone and never by a new search. CYP51 is matched by its family entry (`IPR050529`), not by
the P450 domain, so a bare P450 does not become CYP51.

**Options.** (a) **keep InterPro family entries as the matching basis**; (b) add a sequence-identity floor to a named reference protein of
the family; (c) require both.

**Recommendation: (a) for now, and revisit with a number.** It is the most specific evidence the pipeline already holds, and on Af293 it
produced no false family assignment (none of the 17 candidates matched a panel family at all, β-tubulin included, which is the correct
answer there). The resistance calibration now running (T696) measures the error rate of the whole criterion on an independent set; if family
assignment contributes errors, (b) becomes a measured change rather than a guess.

### B4. Review of the panel

**Options.** (a) mark the panel reviewed as it stands, with B1–B3 applied; (b) mark it reviewed with changes you name; (c) leave it `proposed`.

**Recommendation: (a)**, after B2's three papers are read, so the panel's first reviewed version is the complete one.

---

## What happens to each answer

| Answer | The edit | What changes in a run |
| --- | --- | --- |
| A1 (b) | the S08 entry's MEROPS match id becomes S08A | a kexin produces no virulence row; the dermatophyte and *Aspergillus* subtilisins are unchanged |
| A2, A4 (b) | `class: context_only` on PF12296 and PF08881 | the families are still shown; they inform no level (E5) |
| A3 (b) | `class: virulence_associated` on PF09044 | a KP4 protein reaches E3, not E2, so it is no effector candidate |
| A5, B4 (a) | `curation_status: reviewed` in both files | nothing is computed differently; every row and summary then records that the table it used was reviewed |
| B2 (a) | new cases in the panel, each with its reference and evidence type | a candidate in one of those families gains its family name |
| B3 (a) | nothing | nothing |

Every one of these is data. The code reads the tables and the build scripts check each reference, so an answer takes an edit and a re-run of
`resources/virulence/check_virulence_families.py` or `resources/resistance/build_self_resistance_targets.py`, not a change in the pipeline.
