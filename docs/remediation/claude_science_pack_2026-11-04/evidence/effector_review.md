# Fungal effector and virulence-factor prediction: state of the field through 2026

**An evidence base for a deep effector / virulence annotation submodule in FunSuite-BGC-NP Step 2 (BGC Annotate)**

Prepared 2026-11-04. Every tool release, licence and database statistic in this document was read from a primary
source during preparation, and every DOI was resolved against the Crossref REST API. Items that could not be
verified are named as such in §12 rather than asserted.

---

## 1. Scope, motivation and the problem statement

FunSuite-BGC-NP annotates the proteins of consolidated biosynthetic gene clusters, and — when the optional Step 0
gene-prediction stage has run on a single genomic sequence — every predicted CDS of that sequence, including genes
that no BGC lists. Evidence is recorded as typed rows carrying an evidence class and an evidence level E1–E5, and
reconciled into exactly one role per gene from a fixed approved list. At the commit inspected for this review the
approved role vocabulary is: `scaffold_biosynthesis`, `tailoring`, `precursor_biosynthesis`,
`activation_processing`, `transport`, `regulation`, `resistance_immunity`, `other_enzymatic`,
`starship_machinery`, `te_derived`, `housekeeping_likely`, `unknown_conserved`, `unknown`
(`bgc_annotate/reconcile.py`, `ROLE_WORDS`). **There is no effector or virulence role.** That absence is the first
design decision this review must inform, and §11 argues it should largely be preserved.

The biological motivation is specific. In Pezizomycotina, *Starship* giant transposons mobilise accessory genes
including virulence determinants, and the textbook case — ToxA, horizontally transferred among *Parastagonospora
nodorum*, *Pyrenophora tritici-repentis* and *Bipolaris sorokiniana* — sits inside a transposon
(McDonald et al. 2019, mBio, doi:10.1128/mBio.01515-19). A pipeline that annotates Starship cargo and says nothing
about whether that cargo looks like a virulence determinant is leaving the most interesting signal on the floor.

But the same pipeline must serve **human- and animal-pathogenic Pezizomycotina as a first-class case**, not a
footnote: *Aspergillus fumigatus* and other *Aspergillus* spp., *Histoplasma capsulatum*, *Coccidioides
immitis*/*C. posadasii*, *Blastomyces*, *Paracoccidioides*, *Talaromyces marneffei*, the *Fusarium solani* and
*F. oxysporum* species complexes, *Scedosporium*/*Lomentospora*, *Madurella*, *Exophiala* and the other black
yeasts, the dermatophytes (*Trichophyton*, *Microsporum*, *Nannizzia*) and *Sporothrix*. Starships are documented
in *A. fumigatus* itself (§9.3), so the Starship motivation and the human-pathogen requirement are the same
requirement, not competing ones.

Almost the entire computational effector literature is nonetheless about plant-pathogen apoplastic and
cytoplasmic effectors. §5.6, §5.7 and §10.3 quantify that asymmetry directly from PHI-base, and it is far larger
than the literature's rhetoric suggests: of 24,123 curated pathogen–host interactions, **372** involve a
Pezizomycotina pathogen and a mammalian host, across **13 species**, of which *A. fumigatus* alone accounts for
301. For half of FunSuite's declared biological scope, the effector-prediction toolchain has essentially no
training signal, and the review's recommendations are correspondingly two-track (§11).

Three framings must be kept apart throughout, because nearly every reported performance number silently conflates
them:

1. **Secretion** — does this protein leave the cell? A well-posed, well-benchmarked biophysical question.
2. **Effector** — does this secreted protein act inside or at the interface of a host to manipulate it? A
   biological question whose positive class is defined by experiment, with a few hundred validated fungal members.
3. **Virulence factor** — does deleting this gene reduce virulence? A genetic question whose positive class is
   large (thousands of genes) but mechanistically heterogeneous, and which includes a great many intracellular,
   non-secreted, entirely housekeeping-adjacent proteins.

A tool that predicts (1) cannot be read as predicting (2); a database that records (3) cannot be read as a
reference set for (2). Most of the integration errors available to FunSuite here are errors of that kind, and
the conflation is long-standing enough to have its own review literature (Kanja et al. 2020, Molecular Plant Pathology,
doi:10.1111/mpp.12980).

---

## 2. Methods

**Literature retrieval.** Candidate works were found by (i) bibliographic search of the Crossref REST API
(`api.crossref.org/works?query.bibliographic=`), and (ii) field-scoped and date-scoped queries of the Europe PMC
REST API (`ebi.ac.uk/europepmc/webservices/rest/search`), including `FIRST_PDATE` windows covering 2023–2026 to
catch successors to the established tools. Searches covered the predictor families named in the brief plus
systematic sweeps for protein-language-model effector predictors, structure-based effector family assignment,
Starship cargo, and independent benchmarks.

**Citation verification.** Every DOI reported here was resolved individually against
`https://api.crossref.org/works/<doi>` and the returned title, container title and issue year were compared with
the claim the citation supports. This mattered: six DOIs that are in common circulation for these tools resolved
to entirely different papers (for example, the DOI frequently cited for NetGPI resolves to a paper on secreted
proteins in Gram-negative bacteria, and a widely cited DOI for the ToxA crystal structure resolves to an
*Arabidopsis* TOR–RAPTOR paper). All such cases were corrected by bibliographic search and re-resolved. The
resulting 94-entry bibliography, with resolution status, is `effector_bibliography.tsv`; all 94 resolved.
Years given are Crossref `issued` years, which for online-first journals can precede the cover year by one.

**Release and licence verification.** Tool versions were read from the GitHub REST API
(`/repos/{owner}/{repo}` and `/releases/latest`), the Bioconda recipe tree
(`raw.githubusercontent.com/bioconda/bioconda-recipes/master/recipes/<pkg>/meta.yaml`), CRAN package pages, the
DTU Health Tech service pages (probed per service URL), the EBI InterPro REST API, and the EBI Pfam FTP release
notes. Licences were read from the licence file or, where no licence file exists, from the licence header of the
main source file — EffectorP 3.0, ApoplastP and LOCALIZER are all GPL-3.0-or-later by source header while GitHub
reports `NOASSERTION`, which would be easy to get wrong from the API alone.

**Quantitative work done for this review.** The PHI-base 4.19 release CSV (40,398,816 bytes) was downloaded from
the pinned git tag and tabulated; the 341 distinct pathogen taxids in it were resolved to full lineages at NCBI
Taxonomy via E-utilities, allowing a Pezizomycotina-versus-rest and plant-host-versus-animal-host breakdown
(§5.1, §10.2, `phibase_419_effector_stats.tsv`). Protein-match counts for 22 effector- and virulence-associated
Pfam entries were read from the InterPro API (§8, `effector_pfam_entries.tsv`).

**Deviations.** Six web resources named in the brief — PHI-base's own portal, DFVF, FungalRV, VFDB, Victors and
FunSecKB2 — are hosted on domains outside this environment's network allowlist and could not be probed. Their rows
in the register are marked `NOT VERIFIED` with the reason. For PHI-base this is immaterial, because the
authoritative downloadable artefact is the GitHub data repository, which was read directly. For the others it
means their current release, record count and licence are genuinely unestablished here, and the register's
recommendations for them rest on that uncertainty rather than on an assumed answer.

---

## 3. Secretome and localisation: the step that decides everything downstream

### 3.1 Why the secretome definition dominates recall

Every classical fungal effector predictor is a *conditional* classifier: it answers "given that this protein is
secreted, is it an effector?". The secretome filter therefore sets a hard ceiling on recall, and that ceiling is
measurable. In the only published head-to-head evaluation of secretion tools against a curated set of
*experimentally confirmed* fungal effectors, signal-peptide recall ranged from 84% (DeepSig) to 92% (TargetP 2),
with SignalP 3, 4, 5 and Phobius all around 90% (Jones et al. 2021, Scientific Reports,
doi:10.1038/s41598-021-99363-0). Reading that from the other direction: **8–16% of proteins known to be effectors
are discarded before any effector predictor sees them**, by the best available tool, on a set enriched for the
best-characterised effectors in the field.

The same study names the casualties, which is more informative than the percentage. Confirmed effectors with no
predicted signal peptide included Vdlsc1, Zt103264, PGTG_10537.2, PGTG_16791, BgtAVRa10, FocSix8, BgtAVRk1 and
FolSix12; BghBEC3 was excluded instead for carrying multiple predicted transmembrane domains. These are not
exotic: they include *Verticillium*, *Zymoseptoria*, *Puccinia*, *Blumeria* and *Fusarium* effectors. The authors
further note that because their secretion call combined several tools, studies relying on a single predictor will
lose more (Jones et al. 2021).

The practical consequences for FunSuite are three. First, a secretome definition is a *policy*, not a fact, and
it should be recorded as one. Second, the secretome filter should gate **annotation strength**, not
**candidacy**: a protein that fails the signal-peptide test can still carry effector-family domain evidence, and
suppressing that evidence entirely reproduces a known 8–16% loss. Third — and this is what makes the secretome
step the right foundation for a two-track module — **secretion prediction is the only part of this entire
toolchain that is host-agnostic**. A signal peptide means the same thing in *Trichophyton rubrum* as in
*Zymoseptoria tritici*. Everything layered on top of it (ApoplastP, LOCALIZER, EffectorP) is plant-specific;
the secretome itself is not.

### 3.2 The tools, and what FunSuite already has

FunSuite Step 2 already runs SignalP, DeepTMHMM, DeepLoc and a GPI proxy, alongside InterProScan, eggNOG-mapper,
dbCAN and MEROPS. The gaps relevant here are TargetP, and the *interpretation layer* that turns these outputs
into a declared secretome class.

- **SignalP 6.0** (Teufel et al. 2022, Nature Biotechnology, doi:10.1038/s41587-021-01156-3) remains current.
  Probing the DTU Health Tech service index on 2026-11-04, `SignalP-6.0` resolves and `SignalP-7.0` returns 404 —
  **there is no SignalP 7**. Distribution is licence-gated (DTU academic licence) and SignalP is absent from
  Bioconda, so the pinned asset has to be user-supplied; FunSuite already solves this.
- **TargetP 2.0** (Almagro Armenteros et al. 2019, Life Science Alliance, doi:10.26508/lsa.201900429) had the
  highest confirmed-effector recall (92%) of any secretion caller in the Predector benchmark, and adds the
  mitochondrial/other discrimination SignalP does not make. `TargetP-3.0` also 404s at DTU. This is the clearest
  "add one tool" recommendation in the whole secretome section.
- **Phobius** (Käll et al. 2004, Journal of Molecular Biology, doi:10.1016/j.jmb.2004.03.016) exists to stop an
  N-terminal transmembrane helix being read as a signal peptide. Running SignalP 6 together with DeepTMHMM, as
  FunSuite does, covers most of that, and Phobius's distribution host could not be reached for verification.
- **DeepTMHMM** (Hallgren et al. 2022, preprint, doi:10.1101/2022.04.08.487609) is the current TM step. A
  successor, **DeepTMHMM2**, exists as a 2026 preprint (Teufel et al. 2026, doi:10.64898/2026.08.24.746435) but
  the DTU `DeepTMHMM-2.0` service page returns 404 as of 2026-11-04, so there is nothing to pin. Watch item.
- **GPI anchoring.** NetGPI 1.1 (Gíslason et al. 2021, Current Research in Biotechnology,
  doi:10.1016/j.crbiot.2021.01.001) is current and already wrapped; PredGPI (Pierleoni et al. 2008, BMC
  Bioinformatics, doi:10.1186/1471-2105-9-392) is superseded and its host was unreachable. GPI anchoring is not
  merely a filter — in animal-pathogenic fungi, GPI-anchored cell-wall proteins are a major adhesin and
  immune-evasion class, so the call is *positive* evidence there even as it is a *negative* filter for apoplastic
  effector candidacy.
- **Subcellular localisation.** DeepLoc 2.1 (Ødum et al. 2024, Nucleic Acids Research, doi:10.1093/nar/gkae237;
  preceded by DeepLoc 2.0, Thumuluri et al. 2022, doi:10.1093/nar/gkac278) is current; no DeepLoc 3.0 exists at DTU. The known clipping of sequences above 1,022 aa in the Fast model,
  recorded earlier in this project, is largely irrelevant for effector candidates, which are usually under 300 aa.
- **ApoplastP 1.0.2** (Sperschneider et al. 2017, New Phytologist, doi:10.1111/nph.14946) and **LOCALIZER 1.0.5**
  (Sperschneider et al. 2017, Scientific Reports, doi:10.1038/srep44598) are both GPL-3.0-or-later (verified from
  the source-file headers) and both last released 2020-06-25. Both are *plant-host-specific by construction*:
  ApoplastP's positive class is the plant apoplast, LOCALIZER's destinations are plant chloroplast, mitochondrion
  and nucleus. Neither is meaningful for an *A. fumigatus* gene, and running them unconditionally on
  Pezizomycotina would generate confident, meaningless labels.

### 3.3 Non-classical secretion and partial sequences: two honest limits

Unconventional secretion is real and is repeatedly invoked to explain effectors without signal peptides, but the
available tools are not fit for fungal use. **SecretomeP 2.0** (Bendtsen et al. 2004, Protein Engineering Design
and Selection, doi:10.1093/protein/gzh037) was trained on mammalian and bacterial leaderless secretion;
**OutCyte** (Zhao et al. 2019, Scientific Reports, doi:10.1038/s41598-019-55351-z) is human-centric and web-only.
Applying either to a fungal proteome manufactures a large unvalidated class. The defensible position is to record
*absence* of a signal peptide as a property and decline to assert non-classical secretion.

Partial and mis-predicted gene models are the second limit, and are directly in FunSuite's path because Step 0
predicts the genes. A truncated N-terminus destroys the signal peptide; a fused gene model buries it internally.
FunSuite already carries flags of exactly this shape (`possible_fused_gene_model`, `e1_truncated_integrity`), and
any secretome class it emits should be conditioned on them rather than silently reported as a negative.

Finally, the question of whether fungal and oomycete secretomes need different treatment was addressed
empirically a decade ago and the answer was yes (Sperschneider et al. 2015, Frontiers in Plant Science,
doi:10.3389/fpls.2015.01168) — a useful reminder that a tool validated on one clade's secretome is not thereby
validated on another's, which is precisely the Pezizomycotina-versus-everything question below.

---

## 4. Effector predictors

### 4.1 The EffectorP lineage, and the fact that there is no EffectorP 4

EffectorP established the field. Version 1.0 (Sperschneider et al. 2015, New Phytologist, doi:10.1111/nph.13794)
was the first machine-learning classifier for fungal effectors trained on secretome-derived features; 2.0
(Sperschneider et al. 2018, Molecular Plant Pathology, doi:10.1111/mpp.12682) improved precision; 3.0
(Sperschneider et al. 2022, Molecular Plant-Microbe Interactions, doi:10.1094/MPMI-08-21-0201-R) made the
decisive conceptual change, splitting the problem into **two models — apoplastic and cytoplasmic** — on the
argument that effectors sharing a host compartment share physico-chemical constraints even when they share no
sequence. The authors report estimated false-positive rates of **3% for the apoplastic model and 8% for the
cytoplasmic model** on fungal and oomycete secretomes, and state explicitly that EffectorP 3.0 expands predicted
repertoires beyond small cysteine-rich secreted proteins in fungi and beyond RxLR-motif proteins in oomycetes.
They also report the finding that most matters operationally: **signal-peptide prediction is essential before
EffectorP 3.0, because the cytoplasmic model recognises its signal in intracellular, non-secreted proteins too.**
Run on an unfiltered proteome, the cytoplasmic model will light up.

**Current release state (verified 2026-11-04).** The repository `JanaSperschneider/EffectorP-3.0` has exactly one
tagged release, `v3.0.0-beta`, published 2021-03-22; the most recent commits are 2026-03-31 (two file updates).
Licence is GPL-3.0-or-later, read from the header of `EffectorP.py` — the GitHub API reports `NOASSERTION`
because there is no top-level licence file, which is a trap for automated licence auditing. Installation requires
Python 3 plus **WEKA 3.8.4** unzipped in place (a Java dependency) and EMBOSS `pepstats`. **There is no
EffectorP 4 and no announced successor from that group.** Searches of Crossref and Europe PMC for 2023–2026
returned no EffectorP successor paper.

### 4.2 Predector: the most useful idea in the field, and the least portable package

Predector (Jones et al. 2021, Scientific Reports, doi:10.1038/s41598-021-99363-0) does not introduce a new
classifier. It runs SignalP 3/4/5/6, TargetP, DeepLoc, Phobius, TMHMM, DeepSig, EffectorP 1/2/3, ApoplastP,
`pepstats`, and PHI-base and Pfam/dbCAN homology, then learns a **pairwise learning-to-rank model (XGBoost)** over
the aggregated features. Training used 125 confirmed effectors with 28 held out (and 51/13 effector homologues),
against Swiss-Prot secreted and non-secreted proteins and unlabelled proteomes as negatives. Cross-validated
NDCG@500 was **0.93 (SD 0.009)** on held-out folds versus 0.89 (SD 0.02) on the training folds — a creditable
demonstration of non-overfitting. Twelve features carried the model, including cysteine proportion, small /
non-polar / charged / acidic / basic amino-acid proportions, ApoplastP output, DeepLoc extracellular and membrane
calls, molecular weight, EffectorP scores and raw signal-peptide scores.

Two results from that paper should shape FunSuite's design more than any single predictor's accuracy:

- Predector assigned positive scores to confirmed effectors that **no secretion predictor called secreted**
  (FolSix12 in test; Vdlsc1, Zt103264, PGTG_10537.2, PGTG_16791, BgtAVRa10, FocSix8, BgtAVRk1 in train) and to
  BghBEC3, which carries multiple predicted TM domains. A hard secretion filter would have excluded all of them.
- EffectorP 1 and 2 each mis-classified six effectors within the secreted test subset, while Predector missed two
  of the full test set — at the cost of a higher false-positive rate, which the authors concede, favouring MCC as
  the honest metric on this class imbalance.

Current release is **1.2.7 (2022-08-24)**, Apache-2.0, repository last pushed 2025-07-18. It is a Nextflow
pipeline whose build step requires the user's own licensed SignalP/TargetP/Phobius/DeepLoc tarballs. Embedding
Predector inside FunSuite would duplicate tools FunSuite already wraps and re-import the licence-gated download
problem twice over. **Adopt the model, not the package.**

### 4.3 Motif- and domain-based tools: EffHunter and WideEffHunter

EffHunter (Carreón-Anguiano et al. 2020, Biomolecules, doi:10.3390/biom10050712) and its successor
**WideEffHunter** (Carreón-Anguiano et al. 2022, International Journal of Molecular Sciences,
doi:10.3390/ijms232113567) reject the small-secreted-cysteine-rich definition and search instead for effector
motifs, effector domains and homology to validated effectors, explicitly to capture "non-canonical" effectors.
Their headline claim is that non-canonical effectors are **approximately 90% of effectoromes**.

That number is a definitional artefact, not a measurement. It is the size of the set the method returns under a
recall-maximising definition, with no independently validated positive set to score against. WideEffHunter
(GPL-3.0, repository last pushed 2024-09-06) is nonetheless worth something to FunSuite — but as an *evidence
source* of the kind FunSuite already models (homology to a validated effector is a reference hit; an effector
domain is a domain hit), not as a classifier whose output could set a role. EffHunter itself has no locatable
maintained distribution.

### 4.4 Deep-learning and protein-language-model predictors, 2020–2026

The field's 2020–2026 output is a sequence of increasingly capable models attached to increasingly fragile
distributions.

- **deepredeff** (Kristianingsih et al. 2021, BMC Bioinformatics, doi:10.1186/s12859-021-04293-3) is an
  ensemble deep-learning classifier with separate bacterial, fungal and oomycete models. **It was removed from
  CRAN on 2025-12-16** — the CRAN page states "Package 'deepredeff' was removed from the CRAN repository …
  Archived on 2025-12-16 as issues were not corrected in time"; the archive holds 0.1.0 (2020-10-23) and 0.1.1
  (2021-07-16). The GitHub repository (MIT) was last pushed 2023-09-14. Its R + reticulate + TensorFlow
  dependency chain is unmaintained. This is a hard reject on maintenance grounds alone.
- **FunEffector-Pred** (Wang et al. 2020, IEEE Access, doi:10.1109/ACCESS.2020.2982410) and **Effector-GAN**
  (Wang et al. 2022, Bioinformatics, doi:10.1093/bioinformatics/btac374) have no locatable versioned, licensed
  distribution; Effector-GAN is served from a lab URL. Effector-GAN's methodological core — generating synthetic
  minority samples with a WGAN to fix class imbalance — also warrants caution, because synthetic oversampling
  inflates apparent performance unless the held-out set is strictly untouched by it.
- **EffectorO** (Nur et al. 2023, Molecular Plant-Microbe Interactions, doi:10.1094/MPMI-11-22-0236-TA) and
  **POOE** (Zhao et al. 2024, mSystems, doi:10.1128/msystems.01004-23) are oomycete tools. POOE is included here
  only because its numbers make the architectural point cleanly: frozen ProtTrans embeddings plus a plain SVM
  gave AUPRC 0.804, AUROC 0.893, accuracy 0.874, precision 0.777, recall 0.684 and specificity 0.936 in five-fold
  cross-validation. A frozen protein language model with a simple head is competitive; the heavy machinery is
  optional.
- **DeepEffector** (Li et al. 2026, Plant Physiology, doi:10.1093/plphys/kiag691) is the significant 2026 entrant
  and the closest thing to an EffectorP successor. It uses ProtT5 embeddings for fungi and ESM-1b for oomycetes,
  G-SMOTE oversampling in latent space, and a hybrid multi-head self-attention plus CNN head. The authors report
  outperforming state-of-the-art tools on independent test sets and — unusually and creditably — validated four
  prioritised *Fusarium oxysporum* f. sp. *cubense* TR4 candidates experimentally, confirming secretion,
  host-relevant localisation and suppression of Bax-induced programmed cell death. **But**: the repository
  `TaoLi-bio/DeepEffector` has no licence file and no tagged release (verified 2026-11-04), and the primary access
  route offered is a web server. Under FunSuite's rules — no runtime downloads, no unlicensed third-party
  material — it is currently un-integrable despite being the most scientifically interesting option.
- **PEACE** (2026, doi:10.64898/2026.04.19.719514) is a preprint with no release; watch item only.

### 4.5 TOXiFY is not an effector tool

The brief lists "TOXiFY" among effector predictors. The tool is **TOXIFY** (Cole et al. 2019, PeerJ,
doi:10.7717/peerj.7200), "a deep learning approach to classify **animal venom proteins**". Its positive class is
venom proteins from venomous metazoa. It has no training relationship to fungal secreted effectors and its output
on a fungal proteome would not be interpretable. This is a scope correction, not a performance criticism: the
tool should not be in the candidate set at all.

### 4.6 Training-set leakage, and why it is a real risk here

Leakage has already bitten this project once: f-BGM and BGC-MAC/BGC-MAP are trained on curated BGC collections
that overlap the genomes a user will scan, as recorded earlier in this project's audit. The effector predictors
carry the same exposure in a sharper form, because their positive sets are *tiny*.

Every fungal effector classifier reviewed here draws its positives from the same small pool of experimentally
confirmed plant-pathogen effectors — the same AvrLm, Avr, SIX, ToxA, Ecp, BEC and AVRa proteins recur in
EffectorP's, Predector's, deepredeff's and DeepEffector's training sets. Predector trained on 125 confirmed
effectors; PHI-base 4.19 contains only 151 distinct Pezizomycotina proteins carrying the effector label (§5.1).
Two consequences follow directly:

1. **A benchmark built from PHI-base or from the literature's canonical effectors is, for most of these tools, a
   partially-seen test set.** Any FunSuite calibration must therefore be reported with an explicit statement of
   which positives were plausibly in the tool's training data, and ideally should be stratified — by species, and
   by whether the protein post-dates the tool's release.
2. **Species-held-out evaluation is the minimum credible design.** Random splits over a pool where several
   effectors are homologues of each other (Predector explicitly tracked 51 train / 13 test homologues separately
   for this reason) measure memorisation of families, not generalisation to new ones.

Note also the asymmetry in which direction leakage pushes. For effector *prediction*, leakage inflates apparent
recall. For FunSuite specifically, a worse problem is **self-reference**: if the pipeline both calls a protein an
effector by homology to PHI-base and then counts that call as independent support for a role, it is double-counting
one piece of evidence. FunSuite's typed-evidence model is the right structure to prevent this, but only if the
PHI-base hit and the predictor output are recorded as distinct evidence classes and the reconciliation rule knows
they are correlated.

---

## 5. Fungal virulence-factor predictors and databases

### 5.1 PHI-base: the one resource that should be integrated first

PHI-base is the only large, manually curated, experimentally grounded, openly licensed resource that covers both
plant- and animal-pathogenic fungi (Urban et al. 2024, Nucleic Acids Research, doi:10.1093/nar/gkae1084; earlier
descriptions Urban et al. 2019, doi:10.1093/nar/gkz904 and Urban et al. 2021, doi:10.1093/nar/gkab1037). The 2025
paper describes version 4.17 and the unification of PHI-base 4 data with PHI-Canto curation to form the first
complete PHI-base 5.0.

**Current downloadable release, verified 2026-11-04.** The GitHub repository `PHI-base/data` carries tag
`PHIbase_release_v4.19`, published 2026-03-05, with release notes recording 168 additional curated articles, 353
pathogen genes and 614 interactions relative to 4.18. The repository licence field is **CC-BY-4.0**. The release
CSV `releases/phi-base_v4-19_2026-02-27.csv` is 40,398,816 bytes. This is an ideal pinnable asset: a static file
at an immutable tag.

I tabulated that file directly, resolving its 341 distinct pathogen species taxids to full NCBI lineages. The
results, which are the empirical backbone of this review's recommendations:

| Quantity | Value |
|---|---|
| Interaction records | 24,123 |
| Distinct protein identifiers | 10,968 |
| Distinct pathogen species | 348 |
| Interactions, Bacteria | 12,083 |
| Interactions, **Pezizomycotina** | **8,523** (4,447 proteins, 126 species) |
| Interactions, other Fungi | 2,512 |
| Interactions, Oomycetes | 432 |
| Phenotype `effector (plant avirulence determinant)`, all taxa | 3,458 interactions / **979 proteins** |
| …of which Pezizomycotina | 611 interactions / **151 proteins across 33 species** |
| Fungal pathogens with **animal** hosts | 2,473 interactions / 1,345 proteins |
| …carrying the effector label | **2** |
| Pezizomycotina with plant hosts / animal hosts | 7,534 / 830 interactions |

Phenotype distribution across all taxa: `reduced virulence` 11,814; `unaffected pathogenicity` 5,851;
`effector (plant avirulence determinant)` 3,458; `loss of pathogenicity` 1,389; `increased virulence
(hypervirulence)` 1,370; `lethal` 184. Within Pezizomycotina: `reduced virulence` 4,025; `unaffected
pathogenicity` 2,602; `loss of pathogenicity` 790; `effector` 611; `hypervirulence` 311; `lethal` 142.

Three things follow. First, **PHI-base's only effector vocabulary term is literally "effector (plant avirulence
determinant)"** — the ontology has no animal-pathogen effector concept, which is why fungal–animal interactions
carry two such labels out of 2,473. Second, the entire experimentally validated Pezizomycotina effector set
available for building or evaluating any tool is **151 proteins over 33 species**. Third, the far larger
Pezizomycotina signal in PHI-base is *virulence phenotype*, not effector status: 4,025 reduced-virulence plus 790
loss-of-pathogenicity interactions. A FunSuite submodule that reports **virulence-associated** evidence will have
roughly an order of magnitude more reference material to work with than one that insists on **effector** status,
and will cover animal pathogens instead of excluding them.

The shipped PHI-base 5 export in the same repository (`ensembl/phibase5_interactions_export.csv`, 661,435 bytes)
holds 2,396 interaction rows across 27 columns — rich but, today, two orders of magnitude smaller than PHI-base 4.
Pin 4.19 now; follow 5.x.

### 5.2 FungalRV: the only verified animal-pathogen-trained predictor, predicting the wrong class

FungalRV (Chaudhuri et al. 2011, BMC Genomics, doi:10.1186/1471-2164-12-192) is an SVM trained on **adhesins** of
*Candida albicans*, *C. glabrata*, *Aspergillus fumigatus*, *Coccidioides immitis*, *C. posadasii*, *Histoplasma
capsulatum*, *Blastomyces dermatitidis*, *Pneumocystis* spp. and *Paracoccidioides brasiliensis*, with
likely-intracellular proteins as negatives. Reported performance is high — average MCC 0.89–0.90 across three
models in three-fold cross-validation and overall MCC 0.8702 across eight human-pathogen proteomes at threshold
0.511. It is the only predictor in this review whose positive class comes from animal-pathogenic fungi.

But its class is **adhesion**, not effector activity. Adhesins are genuinely virulence-relevant in animal
pathogens and overlap heavily with GPI-anchored cell-wall proteins, so a FungalRV call is legitimate *adhesin*
evidence. Treating it as an effector call is a category error. Its host (`fungalrv.igib.res.in`) is outside this
environment's allowlist, so its current availability and licence are **not verified**; both must be established
before any integration.

### 5.3 FunVFPred (2026): the most relevant new tool for the animal-pathogen half

FunVFPred (Kaur et al. 2026, iScience, doi:10.1016/j.isci.2026.117217) predicts fungal virulence factors from
UniRep sequence embeddings with conventional classifiers. Trained on experimentally validated virulence factors
of human-pathogenic *Candida* species, the random forest reached **73.4% accuracy and MCC 0.47 in five-fold
cross-validation**, and **85.7% accuracy with MCC 0.71 on an independent *Aspergillus fumigatus* set**. The code
is on GitHub (`ekjotkaurm/FunVFPred`) under a verified **MIT** licence; there is no tagged release, so it would
have to be pinned by commit sha. UniRep embeddings are small enough to run on CPU, so it is feasible on the
32 GB Apple-silicon development host.

This is the first credible candidate for the animal-pathogen side of FunSuite's scope. Three cautions: MCC 0.47
in cross-validation is weak; the independent evaluation is a single species; and the training positives are
*Candida* (Saccharomycotina), while FunSuite targets Pezizomycotina — the *A. fumigatus* result is encouraging
precisely because it is the cross-subphylum test, but one species is not a calibration.

### 5.4 Databases that could not be verified, and ones that are out of clade

- **DFVF** (Lu et al. 2012, Database, doi:10.1093/database/bas032) is a 2012 snapshot. Its host
  (`sysbio.unl.edu`) is outside the allowlist; no later release was located by literature search. Its content is
  largely subsumed by PHI-base 4.19, which is newer, CC-BY and an order of magnitude larger. **Do not vendor data
  whose licence cannot be read.**
- **VFDB** (Liu et al. 2021, Nucleic Acids Research, doi:10.1093/nar/gkab1107) is a bacterial resource; its 2022
  classification scheme is explicitly for bacterial virulence factors. Out of clade.
- **Victors** (Sayers et al. 2018, Nucleic Acids Research, doi:10.1093/nar/gky999) covers human and animal
  pathogen virulence factors across kingdoms, but its fungal fraction is small and overlaps PHI-base; host
  unreachable for verification.
- **FunSecKB2** (Meinken et al. 2014, Computational Molecular Biology, doi:10.5376/cmb.2014.04.0007; original
  FunSecKB, Lum et al. 2011, Database, doi:10.1093/database/bar001) is a precomputed 2014 secretome snapshot. A
  pipeline that computes its own secretome from current tools is strictly better and reproducible.
- **VirulentHunter** (Chen et al. 2025, Briefings in Bioinformatics, doi:10.1093/bib/bbaf271) is a fine-tuned
  protein-language-model virulence-factor predictor with both identification and functional classification. Its
  training database and all its showcase analyses are bacterial (*Mycobacterium tuberculosis* versus *M. avium*,
  IBD gut metagenomes). The repository has no licence file. Not applicable to Pezizomycotina without retraining.

### 5.5 The virulence determinants of human-pathogenic Pezizomycotina are a different biology

This is the section the plant-pathology literature does not write, and it determines half of the integration
design. The human- and animal-pathogen fungal virulence literature is **not organised around secreted
host-manipulating effectors**. Its canonical determinant classes, as reviewed for the most important organism of
the group (Latgé et al. 2019, Clinical Microbiology Reviews, doi:10.1128/CMR.00140-18), are:

1. **Secreted proteases.** The single largest protein class. In *Aspergillus* these include alkaline serine
   proteases and metalloproteases; in the dermatophytes (*Trichophyton*, *Microsporum*, *Nannizzia*) the
   secreted **subtilisins (MEROPS family S08)** and **fungalysins (M36)** are the defining keratinolytic
   virulence arsenal, expanded in gene family size relative to non-keratinophilic relatives. FunSuite already
   runs MEROPS, so this evidence is available at zero marginal cost — and the existing project finding that
   MEROPS non-peptidase homologues (X.9nn) are being classed as peptidases matters more here than anywhere else,
   because it would directly inflate a dermatophyte virulence annotation.
2. **CFEM proteins (Pfam PF05730, 14,313 matches).** Fungal-specific eight-cysteine domain proteins
   (Kulkarni et al. 2003, Trends in Biochemical Sciences, doi:10.1016/S0968-0004(03)00025-2), central to iron
   acquisition and heme uptake in human pathogens as well as to immunity manipulation in plant pathogens. One of
   the very few families that is genuinely informative on both tracks.
3. **LysM chitin-binding proteins (PF01476 and the secreted-effector entries PF30480, PF25139).** Chitin masking
   to evade host immune recognition is a shared strategy: Ecp6 sequesters chitin oligosaccharides from plant
   receptors (de Jonge et al. 2010, Science, doi:10.1126/science.1190859) and the equivalent evasion of
   mammalian chitin recognition is an active area in *Aspergillus*.
4. **Siderophore-mediated iron acquisition** — in *A. fumigatus* a non-ribosomal-peptide pathway, i.e. a BGC.
5. **Thermotolerance and dimorphism regulators** — the defining requirement for *Histoplasma*, *Coccidioides*,
   *Blastomyces*, *Paracoccidioides*, *Talaromyces marneffei* and *Sporothrix*. These are overwhelmingly
   **intracellular regulatory proteins**, invisible to every secretome-based method in this review.
6. **Melanin and cell-wall remodelling** — DHN-melanin in *A. fumigatus* and the black yeasts (*Exophiala*,
   *Fonsecaea*, *Cladophialophora*), again largely a biosynthetic-pathway phenotype, i.e. a BGC.
7. **Secondary metabolites used as virulence factors** — gliotoxin and the wider *Aspergillus* SM arsenal.
8. **Phospholipases** and other secreted lipolytic enzymes.
9. **Allergens**, notably the *Asp f* series, which drive ABPA and allergic disease rather than invasive growth,
   and which have no counterpart in the plant-pathogen effector concept at all.
10. **Genuine intracellular effectors, where established.** The clearest documented case is **Cbp1** of
    *Histoplasma capsulatum*, a secreted, positively selected virulence factor that forms an effector complex
    driving macrophage lysis (Azimova et al. 2022, PLOS Pathogens, doi:10.1371/journal.ppat.1010417). Candidalysin,
    a cytolytic peptide released by proteolytic processing of Ece1 (Moyes et al. 2016, Nature,
    doi:10.1038/nature17625), is the analogous case outside Pezizomycotina. And the *A. fumigatus* secreted
    virulence effector that triggers allergic inflammation via TLR4 (Dang et al. 2022, Nature,
    doi:10.1038/s41586-022-05005-4) is a direct warning against assuming human pathogens have no effectors.

Note what this list implies for tooling. Items 1–3 and 8 are **domain/family evidence FunSuite already computes**
(MEROPS, Pfam via InterProScan, dbCAN). Items 4, 6 and 7 are **secondary metabolism, which is FunSuite's core
competence** — the gliotoxin BGC *is* the virulence annotation for that locus, and no external effector predictor
is needed or helpful. Items 5 and 9 are served by nothing in this review. Item 10 is real but rare.

**No effector predictor in §4 helps with any of these.** The effector framing imported wholesale from plant
pathology does not merely under-serve human-pathogenic Pezizomycotina; it points at the wrong protein classes.

### 5.6 How much human-pathogen reference material actually exists

Measured from PHI-base 4.19 (2026-11-04). Restricting to Pezizomycotina pathogens with **mammalian** hosts
(rodents, primates and other mammals, excluding insect and nematode hosts, which would otherwise inflate the
count with *Beauveria* and *Metarhizium* entomopathogens):

**372 interactions, 258 distinct proteins, 13 species.**

| Species | Interactions |
|---|---|
| *Aspergillus fumigatus* | 301 |
| *Histoplasma capsulatum* | 23 |
| *Fusarium oxysporum* | 13 |
| *Paracoccidioides brasiliensis* | 8 |
| *Trichophyton mentagrophytes* | 6 |
| *Exophiala dermatitidis* | 5 |
| *Trichophyton rubrum* | 5 |
| *Aspergillus nidulans* | 4 |
| *Aspergillus flavus* | 3 |
| *Blastomyces dermatitidis* | 1 |
| *Coccidioides immitis* | 1 |
| *Coccidioides posadasii* | 1 |
| *Sporothrix schenckii* | 1 |

**Species from the user's list with zero Pezizomycotina mammalian-host records in PHI-base 4.19:**
*Talaromyces marneffei*, *Scedosporium* spp., *Lomentospora prolificans*, *Madurella* spp., *Microsporum* spp.,
*Nannizzia* spp., *Fonsecaea* spp., *Cladophialophora* spp., *Fusarium solani*-complex members (the
*F. solani* records present are plant-host).

Phenotype distribution for those 372 interactions, given as *interactions (distinct proteins)*:
`reduced virulence` 210 (157), `unaffected pathogenicity` 97 (78), `loss of pathogenicity` 36 (32),
`increased virulence` 26 (21), `chemistry target` 2 (2), `lethal` 1 (1). **Effector-labelled: zero.**
(Across all fungi with animal hosts the effector label appears twice in 2,473 interactions.) Widening to all
fungi with mammalian hosts — which brings in *Candida* and *Cryptococcus*, outside Pezizomycotina — gives 1,769
interactions over 982 proteins, so even the whole-kingdom mammalian corpus is under a thousand proteins.

Three conclusions follow, and they are the quantitative basis for §11's two-track design:

1. **Only one human-pathogenic Pezizomycotina species has enough curated material to calibrate anything**:
   *A. fumigatus*, with 301 mammalian-host interactions (475 interactions and 276 distinct proteins in total,
   across all hosts). A calibration for *Coccidioides* or *Scedosporium* cannot be built from PHI-base today.
2. **The effector label is unusable on this track.** Any evidence rule for human pathogens must key on the
   *virulence phenotype* terms, not on the effector term.
3. **`unaffected pathogenicity` is the hidden asset.** Those 97 mammalian-host Pezizomycotina interactions
   resolve to **78 distinct proteins** that are experimentally tested negatives — genes altered without a
   virulence effect. There is no comparable negative set anywhere else, and it is what makes even a modest
   human-pathogen calibration possible. Note the size: 78 negatives against 182 distinct proteins carrying
   `reduced virulence` or `loss of pathogenicity` is enough to estimate a transfer threshold, not enough to
   train anything.

### 5.7 What a pipeline can legitimately claim for a human-pathogen fungal gene

Given §5.5 and §5.6, the defensible claim set for a gene in, say, an *A. fumigatus* or *Trichophyton* genome is
narrow and should be stated as such in the output rather than papered over:

**Defensible.**
- *"Secreted (SignalP/TargetP), no TM domain, not GPI-anchored"* — host-agnostic biophysics, E3-grade property.
- *"Secreted peptidase of MEROPS family S08/M36"* — direct, family-level evidence of a canonical dermatophyte
  and *Aspergillus* virulence class. Strong (E2–E3) when the family assignment is unambiguous and the protein is
  secreted.
- *"Carries a CFEM / LysM / hydrophobin / CVNH domain"* — family-level evidence with documented virulence
  association in human pathogens. E3.
- *"GPI-anchored cell-wall protein"* — adhesin-class evidence; E3, and notably a *positive* here where it is a
  *negative* in the plant-effector track.
- *"Homologous to a PHI-base protein with phenotype reduced virulence / loss of pathogenicity in <species> on a
  mammalian host"* — the strongest available statement, E1–E2 depending on identity, coverage and whether the
  reference phenotype was established in the same genus. This is the backbone of the human-pathogen track.
- *"Part of a BGC whose product is a characterised virulence-associated metabolite (e.g. gliotoxin, DHN-melanin,
  a siderophore NRPS)"* — FunSuite's own core output, and for these organisms often the single most informative
  virulence statement available.

**Not defensible.**
- Any EffectorP, ApoplastP or LOCALIZER call. No human-pathogen protein is in their positive sets.
- Any statement that a gene "is an effector" on the basis of being small, secreted and cysteine-rich.
- Any FungalRV call read as an effector call (it is an adhesin predictor).
- Any FunVFPred call used to set a role without local calibration — it is trained on *Candida*
  (Saccharomycotina) and evaluated on one Pezizomycotina species.

**The honest gap.** For human-pathogenic Pezizomycotina there is **no validated, host-matched effector
predictor**, and for nine of the genera in FunSuite's declared scope there is not even curated reference material
in PHI-base. On this track, **curated-database homology plus domain/family evidence is the only defensible
machinery**, and the module should say so explicitly rather than emit a prediction score that implies otherwise.
That is not a deficiency of FunSuite's design; it is the state of the field, and reporting it accurately is more
useful to a user than a confident number with no basis.

---

## 6. Solubility and biophysical predictors

### 6.1 "SoluPlatform" could not be identified

The brief names "SoluPlatform". **No protein-solubility tool of that name exists.** Searches of Crossref, Europe
PMC and the open web on 2026-11-04 returned no such tool. The nearest named entities are: Protein-Sol (Hebditch
et al. 2017, Bioinformatics, doi:10.1093/bioinformatics/btx345); SoluProt (Hon et al. 2021, Bioinformatics,
doi:10.1093/bioinformatics/btaa1102); NetSolP (Thumuluri et al. 2021, Bioinformatics, doi:10.1093/bioinformatics/btab801); PLM_Sol (Zhang et al. 2024, Briefings in Bioinformatics,
doi:10.1093/bib/bbae404); and DSResSol / ProG-SOL / DeepSoluE in the same family. Two unrelated things share the
prefix and may be the source of the confusion: **Solu**, a cloud platform for real-time genomic pathogen
surveillance, and **Soluplus**, a pharmaceutical excipient. Please confirm which was meant.

### 6.2 Solubility prediction has no demonstrated value for effector annotation

This is worth stating plainly because the temptation is real. Every tool in that class is trained on the same
readout: **does this protein express solubly in *Escherichia coli*?** NetSolP's training signal is heterologous
expression outcome; Protein-Sol's is an *E. coli* cell-free solubility dataset; SoluProt's and PLM_Sol's are
soluble-expression datasets. None of them was trained on, validated against, or has any published association
with effector status, virulence function, or secretion in a fungus.

There is a superficially attractive argument that effectors are small, disulfide-rich and compact, so solubility
scores might correlate with effector-likeness. That argument fails twice: the physico-chemical features it
appeals to (cysteine content, size, charge) are *already* the explicit features of EffectorP and Predector, so a
solubility score adds no independent information; and disulfide-rich secreted proteins are exactly the class that
expresses *poorly* in *E. coli*, so the correlation, if any, would run backwards.

**Recommendation: solubility prediction does not belong in effector annotation.** It belongs — legitimately and
usefully — to experimental planning: if FunSuite ever emits a "candidates worth cloning" list, a solubility score
is a sensible column there. It must never contribute evidence to a gene's functional role.

---

## 7. Structure-based effector annotation: where the field actually moved

### 7.1 The core finding

Fungal effectors diversify in sequence far faster than in structure. The consequence, now established across many
independent studies, is that effectors with no detectable sequence similarity fall into a **limited number of
conserved folds**, and can be grouped into families by structural homology (Le Naour-Vernet et al. 2025, New
Phytologist, doi:10.1111/nph.70075 — the current review of the area). This is not an incremental improvement over
sequence methods for family assignment; it is the difference between seeing a family and not seeing it.

The scale of the evidence:

- **Seong & Krasileva 2021** (Molecular Plant-Microbe Interactions, doi:10.1094/MPMI-03-21-0071-R) modelled the
  *Magnaporthe oryzae* secretome, predicting folds for **1,295 of 1,854 secreted proteins (70%)**, with
  template-free modelling capturing **514 folds missed by homology modelling**, including known effectors and
  virulence factors.
- **Seong & Krasileva 2023** (Nature Microbiology, doi:10.1038/s41564-022-01287-6) scaled this to **26,653
  secreted proteins from 14 fungal phytopathogens, six non-pathogenic fungi and one oomycete**, obtaining
  **18,000 successful folds**, and defined **sequence-unrelated structurally similar (SUSS)** effector families.
  Extreme lineage-specific SUSS expansion was found only in obligate biotrophs (*Blumeria graminis*, *Puccinia
  graminis*); the expanded families were the source of conserved sequence motifs such as Y/F/WxC; and new SUSS
  classes contained known virulence factors AvrSr35, AvrSr50 and Tin2.
- **Derbyshire et al. 2023** (Nature Communications, doi:10.1038/s41467-023-40949-9) showed that surface
  frustration re-patterning underlies the structural landscape and evolvability of fungal effectors — i.e. the
  fold is conserved while the surface, which does the biology, is rewritten.

### 7.2 The named structural families

- **MAX** (*Magnaporthe* Avrs and ToxB-like): a β-sandwich core stabilised by a conserved disulfide, defined in
  de Guillen et al. 2015 (PLOS Pathogens, doi:10.1371/journal.ppat.1005228). Revisited at population scale by
  Lahfa et al. 2024 (PLOS Pathogens, doi:10.1371/journal.ppat.1012176), who validated the MAX core in **77 of 94
  orthogroups**, proposed **20 structural groups** within the superfamily, found NMR structures in good agreement
  with AlphaFold2, and reported that **about one third of MAX members remain structural singletons**.
- **ToxA-like β-sandwich**: Ptr ToxA itself is a single-domain β-sandwich carrying an RGD motif (Sarma et al.
  2005, The Plant Cell, doi:10.1105/tpc.105.034918). MAX and ToxA-like folds are related, and ab initio modelling
  of both has been examined directly (Rozano et al. 2023, International Journal of Molecular Sciences, doi:10.3390/ijms24076262).
- **FOLD** (*Fol* dual-domain): defined from the structural repertoire of *Fusarium oxysporum* f. sp.
  *lycopersici* effectors (Yu et al. 2024, eLife, doi:10.7554/eLife.89280).
- **LARS** (*Leptosphaeria* Avirulence and Suppressing): AvrLm4-7, AvrLm3, AvrLm5-9 and AvrLmS-Lep2 are
  structural analogues despite no sequence similarity, with homologues in other phytopathogenic fungi
  (Lazar et al. 2022, PLOS Pathogens, doi:10.1371/journal.ppat.1010664).
- **KP4/KP6 killer-protein-like**: an α/β-sandwich toxin fold (Pfam PF09044, `Kp4`), present in *Zymoseptoria*
  and widely across fungi.
- **RALPH** (RNase-Like Proteins associated with Haustoria): the dominant *Blumeria* effector class, recognised
  by cereal immunity (Spanu 2017, New Phytologist, doi:10.1111/nph.14386).
- **Knottins / cystine-knot** small effectors, and **cerato-platanin**, **NLP/NPP1** (whose fold is shared with
  actinoporin-like cytolysins — Ottmann et al. 2009, PNAS, doi:10.1073/pnas.0902362106), **LysM** (Ecp6;
  de Jonge et al. 2010, Science, doi:10.1126/science.1190859) and **Hce2/Ecp2** (Stergiopoulos et al. 2012,
  Molecular Biology and Evolution, doi:10.1093/molbev/mss143) round out the recurrent set.

Comparable structure-guided secretome analyses now exist for *Venturia inaequalis* (Rocafort et al. 2022, BMC
Biology, doi:10.1186/s12915-022-01442-9), *Puccinia striiformis* (Asghar et al. 2025, PLOS Computational Biology, doi:10.1371/journal.pcbi.1012503),
gall-forming microbes (Mukhopadhyay et al. 2025, eLife, doi:10.7554/eLife.105185), powdery mildews (Ali et al.
2026, Pathogens, doi:10.3390/pathogens15060612) and *Ustilago maydis* (Heinen et al. 2026, Methods in Molecular
Biology, doi:10.1007/978-1-0716-5364-7_30). The approach is now standard practice, not a novelty.

### 7.3 What is computationally realistic on a 32 GB Apple-silicon Mac with no GPU

This is the decisive constraint, and the answer is clean.

**Not realistic: folding the query secretome locally.** AlphaFold2 v2.3.2 (Jumper et al. 2021, Nature,
doi:10.1038/s41586-021-03819-2; Apache-2.0 code) requires GPU and a genetic-database bundle in the terabyte
range. AlphaFold3 v3.0.5, released 2026-10-30 (Abramson et al. 2024, Nature, doi:10.1038/s41586-024-07487-w;
Apache-2.0 code) is worse for FunSuite's purposes: its model parameters are obtained by application and cannot
be redistributed or fetched anonymously, which breaks the "everything pinned at `funsuite setup`, nothing
fetched at run time" rule outright. ColabFold v1.6.3 (Mirdita et al. 2022, Nature Methods,
doi:10.1038/s41592-022-01488-1; MIT) removes the database problem by using a remote MSA server — and thereby
introduces a runtime network dependency, which the same rule forbids. AlphaFold-Multimer-based prediction of
host–pathogen complexes (Homma et al. 2023, Nature Communications, doi:10.1038/s41467-023-41721-9) is
scientifically attractive and even further out of reach on this hardware.

**Realistic: structural *search* rather than structural *prediction*.** **Foldseek** (van Kempen et al. 2023,
Nature Biotechnology, doi:10.1038/s41587-023-01773-0), current release `10-941cd33` (2025-01-19), GPL-3.0, is in
Bioconda at the same version with osx-arm64 builds, runs on CPU, and is the engine the effector-structure
literature actually uses for family assignment. Paired with a **small pinned reference set** of representative
effector-family structures (experimental structures plus AlphaFold DB models for MAX, ToxA-like, FOLD, LARS,
KP4/KP6, RALPH, LysM, NLP, cerato-platanin, Hce2), Foldseek gives structure-based family assignment at a
download cost of tens to hundreds of megabytes rather than terabytes.

**Realistic at the margin: ESMFold for selected candidates.** ESM-2/ESMFold (Lin et al. 2023, Science,
doi:10.1126/science.ade2574) folds from single sequences with no MSA, which is exactly the regime effector
candidates occupy, and small proteins (<300 aa) are tractable on CPU/MPS. The MIT-licensed `facebookresearch/esm`
repository is **archived** (last push 2024-02-07), which is a maintenance risk, but the weights are static,
mirrored and sha256-pinnable. A defensible design is: fold only the shortlist, never the proteome.

The honest summary is that **the structural route is available to FunSuite today only in its search half**. That
half is where the family assignment happens, so this is a much smaller loss than it sounds.

---

## 8. Domain and HMM evidence usable offline

### 8.1 What Pfam actually offers, measured

FunSuite already runs InterProScan, so Pfam-based effector evidence costs **no new dependency, no new download
and no new licence question** — it is a query over output the pipeline already has. The current releases are
**Pfam 38.2** (Mistry et al. 2020, Nucleic Acids Research, doi:10.1093/nar/gkaa913) (from the EBI FTP release notes) and **InterPro 110.0, released 2026-09-03** (from the InterPro
REST release endpoint), both read 2026-11-04.

The value of each entry is bounded by how many proteins it actually matches, so I measured that from the
InterPro API (`effector_pfam_entries.tsv`):

| Pfam | Name | InterPro | Protein matches |
|---|---|---|---|
| PF00293 | NUDIX domain | IPR000086 | 252,948 |
| PF01476 | LysM domain | IPR018392 | 146,382 |
| PF05730 | CFEM domain | IPR008427 | 14,313 |
| PF00187 | Chitin recognition protein | IPR001002 | 12,271 |
| PF01185 | Fungal hydrophobin | IPR001338 | 5,464 |
| PF05630 | Necrosis inducing protein (NPP1) | IPR008701 | 4,672 |
| PF08881 | CVNH domain | IPR011058 | 4,521 |
| PF11917 | DUF3435 (Starship captain, tyrosine recombinase) | IPR021842 | 3,997 |
| PF12296 | Hydrophobic surface binding protein A | IPR021054 | 3,919 |
| PF11327 | Egh16-like virulence factor | IPR021476 | 3,135 |
| PF07249 | Cerato-platanin | IPR010829 | 2,212 |
| PF14856 | Hce2 (Ecp2-like, putative necrosis-inducing) | IPR029226 | 1,843 |
| PF06766 | Fungal hydrophobin 2 | IPR010636 | 1,671 |
| PF30480 | Secreted LysM effector, N-terminal | IPR063594 | 1,612 |
| PF09044 | Kp4 killer toxin | IPR015131 | 916 |
| PF25139 | Secreted LysM effector LysM14, C-terminal | IPR057277 | 349 |
| PF18224 | ToxB N-terminal domain | IPR041450 | 120 |
| PF18661 | Avirulence Effector AvrLm4-7 | IPR040621 | 53 |
| PF08995 | Necrosis inducing protein-1 | IPR015087 | 39 |
| PF11584 | Proteinaceous host-selective toxin ToxA | IPR021635 | 39 |
| PF11529 | *Melampsora lini* avirulence protein AvrL567-A | IPR021608 | 13 |
| PF23364 | MAX effector | IPR057100 | 5 |

Read that table carefully, because it says two opposite things at once.

**The effector-*specific* entries are tiny.** ToxA has 39 matches, AvrLm4-7 has 53, AvrL567-A has 13, and the MAX
effector family — the best-studied structural effector family in fungal pathology, with 77 validated orthogroups
in *Pyricularia oryzae* alone (Lahfa et al. 2024) — has **five** Pfam matches. Pfam cannot do structural-family
assignment for effectors; the HMMs do not exist. This is exactly the gap Foldseek fills (§7.3).

**The effector-*associated* families are large and usable.** CFEM (14,313), Egh16-like (3,135), cerato-platanin
(2,212), Hce2 (1,843), LysM (146,382 overall, with dedicated secreted-LysM-effector entries at 1,612 and 349),
NPP1 (4,672), KP4 (916), hydrophobins and HsbA are real, scannable families with genuine virulence associations.
CFEM in particular is well supported functionally: CFEM proteins manipulate host immunity in *Verticillium
dahliae* (Wang et al. 2022, BMC Biology, doi:10.1186/s12915-022-01254-x) and a CFEM effector targets the NPR1
regulator NIMIN2 (Shang et al. 2023, Plant Biotechnology Journal, doi:10.1111/pbi.14166); the domain itself is a
fungal-specific eight-cysteine domain of proteins implicated in pathogenesis (Kulkarni et al. 2003, Trends in
Biochemical Sciences, doi:10.1016/S0968-0004(03)00025-2). Note also PF11917 (DUF3435), which FunSuite already
uses to call Starship captains — the same scan serves both purposes.

Caveats that must be encoded, not assumed: LysM, NUDIX and chitin-binding domains are overwhelmingly present in
non-effector proteins (NUDIX at 252,948 matches is a general enzymatic domain), so domain presence must be
combined with secretion and size before it means anything; and CFEM's 14,313 matches include many membrane
proteins with structural roles.

### 8.2 CAZymes and peptidases as virulence evidence

dbCAN (current `run_dbcan` **v5.2.9**, released 2026-05-27, GPL-3.0, Bioconda `dbcan` 5.2.9 — all verified
2026-11-04; Zheng et al. 2023, Nucleic Acids Research, doi:10.1093/nar/gkad328) and MEROPS (Rawlings et al. 2017,
Nucleic Acids Research, doi:10.1093/nar/gkx1134) are already in FunSuite. Plant-cell-wall-degrading CAZyme
classes in necrotrophs, and secreted proteases in both plant and animal pathogens, are legitimate
virulence-associated evidence. Neither is an effector call: most CAZymes are metabolic, and FunSuite has already
recorded a specific MEROPS pitfall in this project — non-peptidase homologues (MEROPS X.9nn identifiers) being
classed as peptidases — which would propagate directly into any virulence annotation built on top.

### 8.3 How to avoid calling every small secreted protein an effector

The "small, secreted, cysteine-rich protein" (SSCP) heuristic is the field's oldest and most durable error. It
was criticised at length a decade ago (Sperschneider et al. 2015, PLOS Pathogens, doi:10.1371/journal.ppat.1004806;
Sonah et al. 2016, Frontiers in Plant Science, doi:10.3389/fpls.2016.00126) and the criticism has only
strengthened: EffectorP 3.0's own stated contribution is to expand predictions *beyond* SSCPs, and the structural
work shows effector families that are neither small nor cysteine-rich.

The operational defences, in order of effectiveness:

1. **Never let a size/cysteine threshold alone produce a label.** Record `small_secreted_cysteine_rich` as a
   *property*, at the weakest evidence level, never as a role.
2. **Require convergent, non-redundant evidence.** A prediction (EffectorP) and a physico-chemical property
   (SSCP) are not independent — EffectorP's features *are* those properties. Independent corroboration means a
   different evidence class: a reference hit (PHI-base, Swiss-Prot), a domain hit (CFEM, Hce2, KP4), or a
   structural family hit (Foldseek).
3. **Report the denominator.** A genome-wide effector-candidate count is meaningless without the secretome size
   it came from and the thresholds used. Saprotrophs were included in the Predector benchmark precisely to show
   this: they have smaller secretomes and fewer effector-like proteins, but not zero.
4. **Keep host context explicit.** An apoplastic-effector call on an animal pathogen, or a LOCALIZER
   plant-chloroplast call on a saprotroph, is a type error, not a weak prediction.

---

## 9. ToxA and Starship-borne effectors: what can legitimately be claimed

### 9.1 The established facts

**ToxA.** *ToxA* was transferred between fungal wheat pathogens, producing a new disease (Friesen et al. 2006,
Nature Genetics, doi:10.1038/ng1839). Long-read assemblies later showed that *ToxA* and ~14 kb of surrounding
coding and non-coding DNA form a type II DNA transposon with terminal inverted repeats, named **ToxhAT**, shared
by *Parastagonospora nodorum*, *Pyrenophora tritici-repentis* and *Bipolaris sorokiniana*; in all three it sits
in a 140–250 kb transposon-rich genomic island absent from *toxa⁻* isolates, the Ptr–Pn transfer occurred as part
of an ~80 kb horizontal transfer now decaying, and in *B. sorokiniana* ToxhAT is mobile within the genome
(McDonald et al. 2019, mBio, doi:10.1128/mBio.01515-19). The *P. tritici-repentis* pangenome confirms novel
transposons associated with *ToxA* (Gourlie et al. 2022, BMC Biology, doi:10.1186/s12915-022-01433-w). ToxA
itself is a single-domain RGD-containing β-sandwich (Sarma et al. 2005, The Plant Cell, doi:10.1105/tpc.105.034918),
with Pfam entry PF11584 matching 39 proteins.

**Starships.** Starships are giant cargo-mobilising elements averaging ~110 kb, with conserved components,
present across every major class of filamentous Ascomycetes; 28 distinct elements spanning 27–393 kb were
described initially, with a last common ancestor around 400 Ma, and one element (*Voyager*, inserting into 5S
rDNA) carries a candidate virulence factor whose copy number shows contrasting associations with pathogenic and
saprophytic growth (Gluck-Thaler et al. 2022, Molecular Biology and Evolution, doi:10.1093/molbev/msac109). Their
autonomy was then demonstrated experimentally in *Paecilomyces variotii*, with the HhpA "Captain" tyrosine
recombinase essential for mobilisation into sites with a specific target-site consensus, multiple recent
horizontal transfers identified, and susceptibility to repeat-induced point mutation shown (Urquhart et al. 2023,
PNAS, doi:10.1073/pnas.2214521120). **starfish** (Gluck-Thaler et al. 2024, Nucleic Acids Research, doi:10.1093/nar/gkae327) made annotation systematic: applied to 2,899 genomes of 1,649 fungal species, it
recovers known Starships with **95% combined precision and recall**, expands annotated elements **ten-fold**, and
partitions extant diversity into **11 families** whose cargo "changes rapidly such that elements from the same
family differ substantially in their functional repertoires".

Subsequent work has broadened this: giant transposons prime eukaryotes for rapid evolution via horizontal gene
transfer (Urquhart et al. 2024, Science Advances, doi:10.1126/sciadv.adp8738); they promote strain
heterogeneity in *Aspergillus fumigatus* — an animal pathogen (Gluck-Thaler et al. 2025, mBio,
doi:10.1128/mbio.01092-25); they dominate plastic genomic regions in a plant-pathogenic fungus (Sato et al. 2025, Nature Communications, doi:10.1038/s41467-025-61986-6); a massive mobile element introduced copy-number
variation underlying global thermal adaptation (Tralamazza et al. 2024, Nature Communications,
doi:10.1038/s41467-024-49913-7); and the area now has review treatments at Molecular Microbiology
(Bucknell et al. 2023, doi:10.1111/mmi.15118), Current Biology (Sauters et al. 2025, doi:10.1016/j.cub.2025.04.003) and Nature Reviews Microbiology (Hsieh et al. 2026,
doi:10.1038/s41579-026-01361-4). A dedicated database and toolkit, **starbase**, is in preprint (Forsythe et al. 2025, doi:10.64898/2025.12.04.686951).

### 9.2 What is *not* established

To summarise §9.1: Starships mobilise accessory genes; they transfer horizontally between species; their cargo is
variable even within a family; at least one element carries a candidate virulence factor; ToxA specifically moved
as transposon cargo between three wheat pathogens; and the phenomenon spans plant and human pathogens alike.

The following, by contrast, is **not** established and must not be implied by an annotation:

- **That Starship cargo is enriched for effectors as a general rule.** The starfish analysis found cargo
  functional repertoires predicted to contribute to "diverse biological processes such as metabolism"; the
  effector-rich cases are documented individual elements, not a demonstrated genome-wide enrichment across the
  11 families.
- **That being Starship cargo is evidence that a gene is a virulence factor.** It is evidence about *how the
  gene arrived*, not about *what it does*. ToxA is famous because its function was established by wheat
  pathology, independently of and prior to the transposon work.
- **That horizontal transfer of a given cargo gene occurred**, from a single genome. HGT inference in all the
  cited work rests on comparing multiple assemblies, usually long-read, with flanking non-coding sequence. A
  single-sequence Step 0 run cannot support that claim.

### 9.3 Starships in human-pathogenic Pezizomycotina

Starship-borne cargo **is** documented in a human-pathogenic Pezizomycotina, and the documentation is strong.
Gluck-Thaler et al. 2025 (mBio, doi:10.1128/mbio.01092-25) analysed **519 diverse *Aspergillus fumigatus*
strains**, including 11 newly sequenced with long reads and multiple isolates of the same reference strain, and
identified **20 distinct Starships** generating genomic heterogeneity on timescales relevant to experimental
reproducibility. Critically for this review, the mobilised genes "encode diverse functions, **including known
biofilm-related virulence factors and biosynthetic gene clusters**", and many are differentially expressed
during infection and antifungal exposure in a strain-specific manner.

Three implications for the submodule, and they are substantial:

1. **The Starship motivation and the human-pathogen requirement are the same requirement.** A user scanning an
   *A. fumigatus* Starship is in exactly the position this module is for: cargo of unknown function in an
   organism whose effector predictors do not apply.
2. **Starship cargo in *A. fumigatus* includes BGCs.** That places the question squarely inside FunSuite's
   existing competence rather than outside it — a Starship-borne BGC is annotated by Steps 1–3 already, and the
   virulence statement for such a locus comes from the metabolite, not from an effector predictor.
3. **Strain heterogeneity is a reproducibility problem, not only a biology problem.** Because Starships vary
   among isolates of the same nominal reference strain, any claim FunSuite makes about Starship cargo must be
   anchored to the specific assembly analysed, never to the species.

What remains unestablished for human pathogens, as for plant pathogens: that Starship cargo is *enriched* for
virulence determinants as a general rule. The *A. fumigatus* result is that cargo is functionally diverse and
*includes* virulence factors — which is a different and weaker statement than enrichment.

### 9.4 What a pipeline may and may not claim

The legitimate claim shape for FunSuite is conjunctive and positional: *"gene X lies within a starfish-annotated
Starship element (cargo position), and independently carries effector/virulence evidence of class Y at level Z."*
That is genuinely novel and useful output — it is what a user scanning a Starship wants — and it concedes nothing
that is not supported. FunSuite is already structurally ready for it: `starship_machinery` exists as a role for
the element's own machinery, and the project has already decided that a captain call (coverage ≥ 0.5) gives
`starship_machinery` at E3, or E2 when Pfam and the starfish HMM agree. Cargo annotation is the complementary
half and should be kept strictly separate from machinery annotation.

---

## 10. Benchmarks and the gold-standard problem

### 10.1 There is no independent benchmark

This needs stating bluntly. Systematic searches of Crossref and Europe PMC for 2022–2026 found **no independent,
third-party benchmark of fungal effector predictors**. Every performance number in §4 is author-reported, on an
author-chosen test set, against author-chosen comparators. The closest thing to a neutral comparison is the
Predector paper's benchmarking of the tools it wraps (Jones et al. 2021) — useful, carefully done, and performed
by a group with a stake in the outcome of the comparison.

Two consequences. First, **relative performance claims between these tools should not be propagated by FunSuite**
— the pipeline should report what each tool said, not which tool is best. Second, FunSuite's planned multi-genome
benchmark would be a genuine contribution to the field, not merely internal validation, if it is designed with
held-out species and declared training-overlap.

### 10.2 Class imbalance and the size of the positive set

The numbers from §5.1 bound what any evaluation can claim:

- **Pezizomycotina effector-labelled proteins in PHI-base 4.19: 151, across 33 species.**
- Predector trained on 125 confirmed effectors with 28 held out.
- In a 10,000-protein fungal proteome with perhaps 100 genuine effectors, the prior is **~1%**. At EffectorP
  3.0's stated apoplastic false-positive rate of 3%, a proteome-wide scan yields ~300 false positives against
  ~100 true ones even at perfect recall — a precision below 25% before any other source of error. The cytoplasmic
  model's 8% makes this worse. These false-positive rates are *good*; the arithmetic of rare-class prediction is
  simply unforgiving, and it is why ranking (Predector's approach) beats thresholding.
- Accuracy is therefore useless as a reported metric here. MCC, precision–recall AUC, and precision at fixed
  recall are the defensible choices; the Predector authors reach the same conclusion.

### 10.3 The human- and animal-pathogen gap, quantified

| Slice of PHI-base 4.19 | Interactions | Unique proteins | Species | Effector-labelled |
|---|---|---|---|---|
| Pezizomycotina, plant hosts | 7,534 | — | — | 611 interactions / 151 proteins |
| Pezizomycotina, any animal host | 830 | 550 | 19 | 2 interactions |
| Pezizomycotina, **mammalian** hosts | **372** | **258** | **13** | **0** |
| All fungi, mammalian hosts | 1,769 | 982 | — | — |

PHI-base is not failing here; it is faithfully reporting a literature in which the effector *concept* is a plant
pathology concept — its own vocabulary term is "effector (plant avirulence determinant)". The entire tool
landscape inherits that.

Of the predictors reviewed, **exactly two were trained on human-pathogen material**: FungalRV (adhesins of
*Candida*, *Aspergillus*, *Coccidioides*, *Histoplasma*, *Blastomyces*, *Pneumocystis* and *Paracoccidioides*,
2011) and FunVFPred (virulence factors of *Candida*, independently evaluated on *A. fumigatus*, 2026). Every
other predictor in §4 — EffectorP 1/2/3, Predector, ApoplastP, LOCALIZER, deepredeff, EffHunter, WideEffHunter,
FunEffector-Pred, Effector-GAN, DeepEffector, EffectorO, POOE — is plant-pathogen trained, and in most cases
plant-pathogen *validated* as well.

**For a human-pathogenic Pezizomycotina genome, FunSuite running the standard effector toolchain would be
executing classifiers whose positive class does not occur in its input.** The resulting scores would not be
weakly informative; they would be uncalibrated, and a confident-looking apoplastic-effector probability on an
*A. fumigatus* protein is actively misleading. The register therefore carries a `host_kingdom_applicability`
column stating, per tool, whether it applies to the plant track, the human/animal track, both, or neither.

### 10.4 What a credible Pezizomycotina evaluation set looks like

Given 151 effector-labelled Pezizomycotina proteins, a classification benchmark on effector status alone is
underpowered. A defensible design, scoped to the 3–6 genomes the project's compute budget allows:

1. **Positives, tier 1 (effector):** the PHI-base 4.19 Pezizomycotina effector-labelled proteins, restricted to
   the benchmark species, with every protein tagged by whether it plausibly appears in each tool's training data
   (by release date and by homology to published training sets). Expect tens, not hundreds, per genome.
2. **Positives, tier 2 (virulence):** PHI-base `loss of pathogenicity` and `reduced virulence` proteins for the
   same species (790 and 4,025 Pezizomycotina interactions respectively). This tier is where animal pathogens
   can participate at all.
3. **Negatives:** proteins with PHI-base phenotype `unaffected pathogenicity` (2,602 Pezizomycotina
   interactions) are the single most valuable negative set in existence for this problem, because they are
   *experimentally tested and found not to matter* — far better than random secreted proteins.
4. **Stratification:** by species (held-out species, not held-out proteins), by host kingdom (plant versus
   animal), and by secretome membership.
5. **Metrics:** MCC and precision at fixed recall, reported separately per tier and per host kingdom; never
   accuracy.
6. **Declared leakage:** for each tool, state which positives were plausibly in training. Where this cannot be
   determined, say so.

Candidate genomes already resolved in this project (*A. nidulans* FGSC A4, *A. terreus* NIH2624, *P. rubens*
Wisconsin, *F. graminearum* PH-1, *B. cinerea* B05.10, with *A. niger* in reserve) are a reasonable base for the
plant track: *F. graminearum* (1,978 PHI-base interactions) and *B. cinerea* (626) carry by far the most
reference material.

For the human-pathogen track there is realistically **one** usable benchmark genome: ***A. fumigatus***, with
475 PHI-base interactions over 276 distinct proteins; 301 of those interactions (208 distinct proteins) are on
mammalian hosts, including 84 interactions over **67 distinct proteins** with the experimentally tested
`unaffected pathogenicity` phenotype. Across the whole mammalian-host Pezizomycotina slice the negative set is
97 interactions over **78 distinct proteins**. Af293 is already the
project's reference genome, so this costs nothing extra. *Histoplasma capsulatum* (23 interactions) is the only
dimorphic human pathogen with a non-trivial record count and could serve as a held-out species — with the
caveat that 23 interactions supports a sanity check, not a calibration. No *Coccidioides*, *Scedosporium*,
*Talaromyces* or *Madurella* benchmark is possible from curated data today, and the module should not pretend
otherwise. **The human-pathogen track's calibration target should therefore be the homology-transfer rules
(identity/coverage thresholds for PHI-base reference hits) rather than any predictor's score threshold**, because
only the former can be evaluated with the material that exists.

---

## 11. Recommended integration design

### 11.0 The governing decision: two tracks, with host context as an explicit input

Every recommendation below follows from one observation established in §5.5–§5.7 and §10.3: **the evidence that
works for plant-pathogenic Pezizomycotina and the evidence that works for human/animal-pathogenic Pezizomycotina
are largely disjoint.** The secretome, domain/family, peptidase, CAZyme, PHI-base-homology and structural-search
layers are shared; the effector-classifier layer is plant-only and the adhesin/VF-classifier layer is
human-only.

**Should host context be an input to the module? Yes — and it should be an explicit, recorded, optional one.**
The alternatives are worse:

- *Infer the host from the organism.* Fragile and sometimes wrong: *Fusarium oxysporum* is in PHI-base with both
  plant (339) and mammalian (13) host interactions; *Aspergillus flavus* appears with both. Lifestyle inference
  from genome content is an open research problem, not a pre-flight step.
- *Run everything and let the user judge.* This is the error the module exists to avoid. An ApoplastP
  probability on a *Trichophyton* protein is not weak evidence; it is a type error, and shipping it invites
  exactly the over-claiming that FunSuite's evidence model is designed to prevent.

Concretely: a `host_context` parameter taking `plant`, `animal`, `both` or `unknown`, defaulting to `unknown`.
Under `unknown`, run only the host-agnostic layers and record the plant-specific tools as *not run, host context
undeclared* — a visible, explainable absence rather than a silent one. This is a small amount of configuration
that prevents a whole category of invalid output, and it is the one design decision in this review that should
be settled before any code is written.

### 11.1 Ranked recommendation

**Tier 1 — integrate now. Host-agnostic, licence-clean, pinnable, zero or near-zero new dependency.**

1. **PHI-base 4.19 as a pinned reference set, with homology transfer.** CC-BY-4.0, a single 40.4 MB CSV at an
   immutable git tag, covering 8,523 Pezizomycotina interactions across 126 species on both host tracks. Build a
   DIAMOND/HMM-searchable reference at `funsuite setup`, exactly as FunSuite already does for MIBiG, FunBGCs and
   Swiss-Prot. This is the highest-value single addition in this review and the only one that serves both
   tracks. Contributes: **reference evidence, E1–E2** where the reference phenotype is experimentally
   established and the alignment passes identity/coverage gates; **E3** on weaker alignments.
2. **Effector- and virulence-family domain evidence from the InterProScan output FunSuite already produces.**
   The 22 Pfam entries in §8.1, read from the existing scan — no new tool, no new download, no new licence. CFEM,
   LysM (incl. the secreted-effector entries), Hce2, cerato-platanin, NPP1, KP4, hydrophobins, HsbA, Egh16-like,
   CVNH on both tracks; ToxA/ToxB/AvrLm4-7/AvrL567-A as plant-track specifics. Contributes: **domain evidence,
   E3** (E2 where the family is effector-specific *and* the protein is secreted).
3. **An explicit, recorded secretome class**, built from the SignalP/DeepTMHMM/NetGPI/DeepLoc outputs FunSuite
   already has, **plus TargetP 2.0** (the one new secretome tool worth adding; highest confirmed-effector recall
   at 92%). Conditioned on the gene-model integrity flags FunSuite already carries. Contributes: a **property**,
   not a role; and a gate on the strength — never the existence — of downstream evidence.
4. **Peptidase-class virulence evidence from the existing MEROPS annotation**, with the non-peptidase-homologue
   (X.9nn) defect fixed first. Weighted explicitly on the human-pathogen track (S08 subtilisins, M36
   fungalysins). Contributes: **family evidence, E3**.
5. **Starship cargo position from the existing starfish annotation**, recorded as a positional attribute of a
   gene, strictly separate from the `starship_machinery` role. Contributes: **context, never a role**.

**Tier 2 — integrate next, in this order.**

6. **EffectorP 3.0**, gated on `host_context ∈ {plant, both}` and on secretome membership. GPL-3.0-or-later,
   pinnable (GitHub tarball plus WEKA 3.8.4 zip), CPU-only, osx-arm64-capable. Report both the apoplastic and
   cytoplasmic probabilities separately with the tool's own stated false-positive rates (3% / 8%) attached.
   Contributes: **prediction evidence, E4** — see §11.2.
7. **Foldseek plus a small curated reference structure set**, for structural family assignment. GPL-3.0,
   Bioconda, osx-arm64, CPU. Two reference sets will be needed, one per track (§11.4). Contributes: **structural
   family evidence, E3**, and uniquely it can assign a family where sequence methods see nothing.
8. **FunVFPred**, gated on `host_context ∈ {animal, both}`, after local calibration on the *A. fumigatus*
   material (§10.4). MIT, CPU-feasible, pin by commit sha. Contributes: **prediction evidence, E4**, capped
   until calibrated — see §11.2.
9. **FungalRV as adhesin evidence**, if and only if its distribution and licence can be verified. Labelled
   `adhesin`, never `effector`. Contributes: **prediction evidence, E4**, human-pathogen track only.

**Tier 3 — watch, do not integrate yet.**

10. **DeepEffector** — best 2026 science, currently no licence and no release.
11. **DeepTMHMM2** — preprint only, nothing to pin.
12. **PHI-base 5.x** — follow as it grows past PHI-base 4.
13. **ESMFold** on shortlisted candidates only — feasible, but adds a multi-GB asset for marginal gain over
    Foldseek against a good reference set.
14. **WideEffHunter's motif/domain catalogue** — useful content, GPL-3.0, but its third-party data components
    need a file-by-file licence check before anything is vendored.

**Reject: Predector as a package** (duplicates wrapped tools, re-imports licence-gated downloads — adopt its
*model* instead), **deepredeff** (removed from CRAN 2025-12-16), **EffectorO / POOE** (oomycete), **EffHunter /
FunEffector-Pred / Effector-GAN** (no verifiable licensed distribution), **VirulentHunter / VFDB** (bacterial),
**TOXIFY** (animal venom proteins), **SecretomeP / OutCyte** (wrong training organisms), **PredGPI** (superseded),
**FunSecKB2** (precomputed snapshot), **all solubility predictors** (wrong question — §6.2), **DFVF / Victors**
(licence and release unverifiable), **AlphaFold2/3 local prediction** (infeasible and, for AF3, un-pinnable).

### 11.2 What each class of evidence may legitimately contribute, and at what strength

Mapping onto FunSuite's E1–E5 scheme, and respecting the rule that E5 never informs a role:

| Evidence class | Example | Strength | May it set a role? |
|---|---|---|---|
| Curated reference hit, experimental phenotype, same genus | PHI-base `loss of pathogenicity`, ≥50% id, ≥70% cov | E1–E2 | Yes |
| Curated reference hit, cross-genus or weaker alignment | PHI-base hit at lower identity | E3 | Contributes; should not decide alone |
| Effector-specific domain in a secreted protein | ToxA (PF11584), Hce2 (PF14856), KP4 (PF09044) | E2–E3 | Contributes |
| Virulence-associated family | CFEM, LysM, cerato-platanin, S08/M36 peptidase | E3 | Contributes |
| Structural family hit (Foldseek) to a characterised family representative | MAX, LARS, FOLD, ToxA-like | E3 | Contributes |
| Secretome class | SP+, no TM, not GPI | property | No — it is a gate, not a role |
| Effector classifier output (EffectorP 3.0) | apoplastic p = 0.87 | **E4, capped** | **No** |
| Virulence classifier output (FunVFPred, FungalRV) | VF p = 0.8 | **E4, capped** | **No** |
| Physico-chemical heuristic (SSCP) | <300 aa, SP+, ≥4 Cys | **E5** | **No, by definition** |
| Starship cargo position | inside a starfish element | context attribute | No |
| Solubility score | NetSolP | **not evidence** | No |

The capping of classifier output at E4 is the central judgement of this review, and it is not a slight on
EffectorP. It follows from three verified facts: there is no independent benchmark of these tools (§10.1); their
false-positive rates, though good in absolute terms, give sub-25% precision at realistic prevalence (§10.2); and
their training positives overlap the reference sets FunSuite would evaluate them against (§4.6). An E4 call that
*corroborates* an E2 domain or reference hit is valuable; an E4 call standing alone is a candidate, not a
finding.

### 11.3 What must be measured before any of this sets a gene's role

Nothing in Tier 1 or Tier 2 should be allowed to decide a role until the following are measured and recorded as
versioned policy constants, on the 3–6 genome budget available:

1. **PHI-base homology-transfer thresholds** — identity, coverage and bitscore floors at which a PHI-base hit
   earns E1/E2 versus E3, measured separately for plant-track and human-track references, and separately for
   within-genus versus cross-genus transfer. This is the single most important calibration, because it is the
   backbone of both tracks and the *only* defensible machinery on the human track (§5.7).
2. **Precision at fixed recall for EffectorP 3.0 on held-out species**, using PHI-base effector-labelled
   Pezizomycotina proteins as positives and `unaffected pathogenicity` proteins as negatives, with declared
   training overlap per protein. Report MCC and PR-AUC, never accuracy.
3. **FunVFPred on *A. fumigatus***, against the 301 mammalian-host interactions (208 distinct proteins) as
   positives and the 67 distinct `unaffected pathogenicity` proteins as tested negatives, before it is
   permitted to emit anything above E5.
4. **The secretome recall penalty on the project's own data** — how many PHI-base reference proteins in the
   benchmark genomes fail FunSuite's secretome gate. The literature value is 8–16%; FunSuite should know its own.
5. **Foldseek reference-set coverage** — what fraction of each benchmark secretome gets any structural family
   call, reported separately per track. Expect this to be low on the human track, and record it rather than
   hiding it.
6. **The false-positive load at the chosen thresholds**, expressed as candidates per megabase, so a user can see
   the cost of the setting.

Each of these belongs in `TOOL_DEFAULTS` or `annotation_policies.yaml` as a named constant with the measurement
that produced it, per FunSuite's rule 3.

### 11.4 Two reference sets, not one

The Foldseek and PHI-base reference sets must each be built in two host-specific halves, because a single
blended set would silently give plant-track coverage to human-track queries and vice versa:

- **Plant track:** representative structures for MAX, ToxA-like, FOLD, LARS, RALPH, LysM/Ecp6, NLP/NPP1,
  cerato-platanin, Hce2, KP4/KP6, knottins; PHI-base references restricted to plant-host interactions.
- **Human/animal track:** solved and modelled structures for the *Asp f* allergen series, dermatophyte
  subtilisins (S08) and fungalysins (M36), CFEM proteins, fungal LysM proteins, *Histoplasma* Cbp1 and
  *A. fumigatus* biofilm-associated virulence factors; PHI-base references restricted to mammalian-host
  interactions (372 interactions over 258 distinct proteins, of which 182 carry a `reduced virulence` or
  `loss of pathogenicity` phenotype). This set does not exist today and would have to be assembled — that is a real
  piece of work and should be scoped as such, not assumed.

### 11.5 What NOT to do

1. **Do not add an `effector` role to the approved role list.** "Effector" is a statement about host interaction,
   not about a gene's function in a cluster or element, and the approved roles are functional. Carry effector and
   virulence status as **typed evidence rows and gene attributes** alongside the role. If a role is eventually
   wanted, `virulence_associated` is the defensible word, because it matches what PHI-base actually records and
   it works on both tracks; `effector` does not.
2. **Do not run the plant-pathogen effector toolchain on human-pathogen input.** EffectorP, ApoplastP and
   LOCALIZER have no human-pathogen proteins in their positive sets. Their output on *Aspergillus*,
   *Histoplasma*, *Coccidioides*, *Trichophyton* or *Exophiala* is uncalibrated, and an apoplastic-effector
   probability for an organism with no apoplast is not a weak result but a meaningless one.
3. **Do not hard-filter candidacy on the secretome.** A known 8–16% of confirmed effectors fail signal-peptide
   prediction, including named cases (FolSix12, BghBEC3, Vdlsc1, BgtAVRk1 and others). Gate the strength, not the
   existence, of the evidence.
4. **Do not let SSCP status, alone or with a classifier that uses the same features, produce a label.**
   EffectorP's features *are* size, cysteine content and charge; an SSCP flag adds no independent information,
   and treating the two as corroborating is double-counting.
5. **Do not report cross-tool "consensus" as independent support.** Predector, EffectorP, deepredeff and
   DeepEffector draw positives from substantially the same few hundred confirmed plant-pathogen effectors. Their
   agreement measures shared training data as much as shared signal. FunSuite's typed-evidence model must record
   correlated sources as correlated.
6. **Do not vendor DFVF, FungalRV, Victors or any other dataset whose licence has not been read from its
   upstream source.** FunSuite rule 4 is explicit, and none of these licences could be verified here.
7. **Do not use solubility prediction as effector evidence.** It answers "will this express in *E. coli*"
   (§6.2). If it appears at all, it belongs in an experimental-planning output.
8. **Do not fold the query secretome locally.** AlphaFold2 needs GPU and terabyte databases; AlphaFold3's weights
   are application-gated and cannot be pinned by sha256; ColabFold needs a remote MSA server at run time. Use
   Foldseek against a pinned reference set, and ESMFold only on a shortlist.
9. **Do not claim horizontal transfer, or Starship-driven virulence acquisition, from a single assembly.**
   Report cargo position and functional evidence as separate, conjunctive statements (§9.4).
10. **Do not propagate relative tool rankings.** There is no independent benchmark (§10.1). Report what each tool
    said; do not assert which is better.
11. **Do not report a genome-wide effector-candidate count without its denominator** — secretome size, host
    context and thresholds. A bare number is uninterpretable and invites comparison across genomes that were
    filtered differently.
12. **Do not treat a FungalRV adhesin call as an effector call**, or a PHI-base `reduced virulence` phenotype as
    evidence of secretion. Keep the three questions of §1 separate in the data model, not merely in the prose.

---

## 12. What could not be verified

Stated explicitly, as required.

- **DFVF, FungalRV, VFDB, Victors, FunSecKB2 and the PHI-base web portal**: hosted on domains outside this
  environment's network allowlist (`sysbio.unl.edu`, `fungalrv.igib.res.in`, `www.mgc.ac.cn`, `phidias.us`,
  `bioinformatics.ysu.edu`, `www.phi-base.org`). Their current release, record counts and licences are therefore
  **unverified**, and the register says so rather than quoting figures from secondary sources. For PHI-base this
  is immaterial because the authoritative artefact is the GitHub data repository, which was read directly; for
  the others it is the reason they are not recommended.
- **Phobius, PredGPI, Protein-Sol, OutCyte, Effector-GAN, POOE web servers**: hosts not reachable; versions and
  licences unverified.
- **EffHunter and FunEffector-Pred**: no canonical code repository could be located by GitHub search.
- **DeepEffector, VirulentHunter, EffectorO**: repositories located and inspected; **no licence file exists** in
  any of them (verified absent 2026-11-04, checked under both `master` and `main`). This is a verified negative,
  not an unverified claim.
- **MEROPS release version**: the EBI FTP `current_release` listing was read (it contains `meropsweb121.tar.gz`,
  consistent with release 12.1), but the FTP host then returned proxy errors and the version string was not
  confirmed from a release note.
- **AlphaFold2 parameter licence and AlphaFold3 weight terms**: the code licences were read from the GitHub API
  (both Apache-2.0); the separate parameter/weight terms were not re-read in this session.
- **Model and database download sizes** marked "not measured": asset sizes were not downloaded and measured
  except where stated (the PHI-base CSVs, which were).
- **DTU Health Tech licence terms**: the service pages were fetched and their licence wording detected
  (academic/commercial split), but the full licence text was not read line by line.
- **"SoluPlatform"**: no tool of this name could be found in Crossref, Europe PMC or the open web (§6.1).
  Please confirm what was meant.
- **Bioconda availability** was checked by recipe presence in the `bioconda-recipes` master tree;
  `api.anaconda.org` is on this environment's deny list, so published-package metadata (build strings,
  per-platform subdir availability) could not be queried. osx-arm64 availability statements that are not marked
  "verified" are therefore inferences from the implementation language, not confirmed builds.

### Deviations from full scope

- Six named web resources could not be probed (above); their register rows are marked `NOT VERIFIED` with the
  reason, and no record count or licence is claimed for them.
- No new benchmark was run; all performance figures are as reported by the cited authors, except the PHI-base
  and Pfam statistics, which were computed here from the pinned releases.
- Platform support (osx-arm64 / linux-amd64) was assessed from implementation language, dependency stack and
  Bioconda recipe presence. No tool was installed or executed in this session.

---

## Companion files

- `effector_tool_register.tsv` — 47 candidate tools and databases, 22 columns including
  `host_kingdom_applicability`, verification provenance per field, and an integrate-now / integrate-later /
  reject recommendation with rationale.
- `effector_bibliography.tsv` — 95 references, every DOI resolved against Crossref with resolved title,
  container, year, first author and the claim it supports.
- `phibase_419_effector_stats.tsv` — the PHI-base 4.19 tabulation underlying §5.1, §5.6 and §10.
- `effector_pfam_entries.tsv` — the 22 Pfam entries of §8.1 with InterPro accessions and protein-match counts,
  read from the InterPro API.
