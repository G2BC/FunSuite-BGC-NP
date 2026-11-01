# Step 4 — Chemical Classification

## 1. Overview & Architecture

The Chemical Classification step of **FunSuite-BGC-NP** consumes the Chemical Structure predictions (`chemical_structure/chemical_structure.json`, or the BGC Mining `consolidated/fungi_bgc_consolidated.json` when Chemical Structure output is absent; the run says so, see "Input report and exit status" in section 4) and writes one `ChemicalClassification` record per BGC. For BGC-MAC and CHAMOIS (both opt-in: only when the run asks for them) it also reads the BGC Mining report (each BGC's scaffold, span and antiSMASH evidence) and the antiSMASH region files under `antismash/`, to locate the region each BGC's coordinates fall in (§2.7, **Region lookup**); the Snakemake rule declares the BGC Mining report as an input. A Chemical Structure input also takes each BGC's MIBiG top hit from that report (`mibig_chemical_class`, §2.2). Six sources fill the record (BGC-MAC and CHAMOIS only when asked for: both are opt-in, decision 55 and T101); every other field is left `null` and declared as such in `metadata.provenance`:

| Field(s) | Producer | Provenance |
| :--- | :--- | :--- |
| `bgc_mac_prediction`, `bgc_mac_probabilities`, `bgc_mac_top_probability`, `bgc_mac_role`, `bgc_mac_correctness_note` | BGC-MAC ensemble (`BgcMacMapRunner`, upstream EvoCatalysis code, run in conda env `funsuite-bgc-mac-map` by one batch-driver process per sample, T85) on the BGC's regional GenBank file. **Opt-in since decision 55 (T455): `funsuite chemical-classification --bgc-mac` or `chemical_classification.bgc_mac.enabled: true`; a web job never runs it** (§2.6) | BGC-MAC model output, `metadata.provenance.bgc_mac = upstream:bgc-mac@zenodo-20688675`; a secondary opinion (`bgc_mac_role = secondary_opinion`) that never sets a class, with the measured correctness in `bgc_mac_correctness_note`; `null` (`not_computed`) when BGC-MAC was not requested (the report says `metadata.bgc_mac = not_requested`) or whenever upstream produced no value, with the reason in the report's `metadata.bgc_mac_warnings` |
| `chamois` | CHAMOIS (`chamois.py`, T51; **opt-in since T101**: `funsuite chemical-classification --chamois`): the upstream `chamois predict --cds` 0.2.2 run once over the distinct regional GenBank files of the sample, locally in conda env `funsuite-chamois` (`FUNSUITE_CHAMOIS_ENV`) | CHAMOIS output, `chamois.method` = `metadata.provenance.chamois = upstream:chamois@<version>`; the ChemOnt classes above upstream's 0.5 call with their probabilities and the record's information content; `null` (`not_computed`) when CHAMOIS was not requested (the default: `metadata.chamois_skipped: true`, `metadata.chamois_reason`, the record's `metadata.chamois_requested: false`) or, when it was requested, whenever it produced no value for the BGC, with the reason in the report's `metadata.chamois_warnings` and the record's `metadata.chamois_error`. Never fills the `classyfire_*` fields |
| `mibig_chemical_class` | Copied verbatim from the BGC Mining `mibig_top_hit.cluster_type` (T106): MIBiG's biosynthetic class as KnownClusterBlast writes it, not a ChemOnt or NPClassifier class | BGC Mining MIBiG top hit (its `method` names the producer); `null` when the hit may not name the BGC (T503: `label_eligible` `false`), when the BGC has no MIBiG hit (FunBGCeX's FunBGCs entry, `funbgcs_similar_bgc`, is not one and is never read, T134), when the hit carries no `cluster_type`, or when a Chemical Structure input's hit could not be read, with the reason in the record's `metadata.mibig_chemical_class_reason` |
| `funsuite_rule_based_class` | `rule_based_class()`: a string rule over the BGC Mining consensus class | `method: funsuite-heuristic:class-rule`; `null` (`not_computed`) outside the rule |
| `classyfire_kingdom` / `_superclass` / `_class` / `_subclass` | `ClassyFireClient` (`classyfire.py`, T39): RDKit InChIKey per unique Chemical Structure `predicted_structure_smiles`, `GET /entities/{InChIKey}.json` on the Fiehn HTTPS mirror, then on the Wishart origin, then a `POST /queries.json` that is polled; cached on disk | ClassyFire service answer, `metadata.provenance.classyfire = upstream:classyfire@<classification_version>` (`2.1`), every level with its `chemont_id` in `metadata.classyfire`, and how the answer was matched to the structure (`matched_on`, T462: `exact_inchikey`, or `stereo_free_inchikey` for the entity of the structure without its stereochemistry, §2.4); `null` (`not_computed`) when the BGC has no SMILES, with `--skip-classyfire`, when RDKit cannot parse the SMILES, when ClassyFire holds no classification for the structure, or when the service failed after bounded retries, with the reason in the report's `metadata.classyfire_warnings` |
| `npclassifier_pathway` / `_superclass` / `_class` | `NPClassifierDriver` (`npclassifier.py`, T38, T191): upstream NP-Classifier's own function (`_process_full_classification` of `app.py` at the pinned commit) called by one batch-driver process of conda env `funsuite-npclassifier` (`FUNSUITE_NPCLASSIFIER_ENV`) on every unique Chemical Structure `predicted_structure_smiles`; no service, no network | upstream's answer, `metadata.provenance.npclassifier = upstream:npclassifier@<commit>-zenodo-5068687` (the pinned commit and the model record), the verbatim lists, `isglycoside`, the commit, the model files and the TensorFlow version in `metadata.npclassifier`; `null` (`not_computed`) when the BGC has no SMILES, with `--skip-npclassifier`, or when upstream raised on the SMILES or the driver failed, with the reason in the report's `metadata.npclassifier_warnings` |
| `scaffold_family`, `confidence` | none | always `null`; `metadata.provenance.scaffold_family = not_computed` |

**ClassyFire is the only external chemical-taxonomy service Chemical Classification calls, NP-Classifier runs locally (T191), and both are given the predicted SMILES, never the consensus class.** CHAMOIS (§2.7) is a local tool that predicts ChemOnt classes from the genes instead, so it also classifies a BGC Chemical Structure gave no SMILES; its classes stay in their own block. Earlier versions filled the ClassyFire and NPClassifier fields from an if/elif table keyed on the consensus class and attached hard-coded confidence values; that output was not produced by either tool and has been removed (T10). Since T38 and T39 every taxonomy value is an answer of the tool that produced it (a local run of upstream NP-Classifier, or the ClassyFire service), carries that tool's provenance label, and is `null` otherwise.

```
   Chemical Structure predictions (chemical_structure.json)   or   BGC Mining consolidated report
                                   │
                                   ▼
         ┌──────────────────────────────────────────────────┐
         │                ChemicalClassifier                │
         │  • BGC-MAC opinion on the regional GenBank (opt-in)│
         │  • CHAMOIS ChemOnt classes from the genes of     │
         │    each distinct regional GenBank (opt-in, one   │
         │    local run per sample)                         │
         │  • MIBiG top-hit class copied from BGC Mining    │
         │  • FunSuite rule-based class (consensus string)  │
         │  • NP-Classifier (local driver) on every unique   │
         │    SMILES, one process, no network               │
         │  • ClassyFire REST lookup per unique SMILES      │
         │    (RDKit InChIKey; mirror → origin → query)     │
         └─────────────────────────┬────────────────────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    ▼                             ▼
       [chemical_classification.json]   [chemical_classification.tsv]
       • Full structured report      • 22 tabular columns (incl. `method`)
```

---

## 2. Labels Assigned by Chemical Classification

### 2.1 FunSuite rule-based class (`funsuite_rule_based_class`)
A string rule over the BGC Mining consensus label (`rule_based_class` in `chemical_classification.py`). It never inspects monomers or SMILES and never echoes an unrecognised class back as a label.

| Consensus class contains | `funsuite_rule_based_class` |
| :--- | :--- |
| `NRPS` and not `PKS` | `NRP` |
| `HYBRID`, or both `PKS` and `NRPS` | `Polyketide+NRP` |
| `PKS` or `POLYKETIDE` | `Polyketide` |
| `TERPENE` | `Terpene` |
| `INDOLE` or `ALKALOID` | `Alkaloid` |
| anything else (`RiPP`, `Saccharide`, `Other`, `Unknown`, ...) | `null` |

A record whose rule fired carries `method: funsuite-heuristic:class-rule`; otherwise `method: not_computed`.

### 2.2 MIBiG hit class (`mibig_chemical_class`)
The `cluster_type` of the BGC Mining `mibig_top_hit`, copied unchanged (T106). It is **MIBiG's biosynthetic class, not a ChemOnt or NPClassifier class**: the fourth column of KnownClusterBlast's `clusters.txt`, which antiSMASH's own KnownClusterBlast record (`method: upstream:antiSMASH@<version>`) and `mibig_blast.py`'s summary entry (`method: upstream:antismash-kcb-algorithm@8.0.4`) both carry. In the `knownclusterblast/4.0` database the 2432 references use strings such as `PKS` (475), `NRPS:Type I` (455), `other:other` (304), `NRPS:Type I+PKS` (198), `ribosomal:RiPP` (125), `terpene` (122), `saccharide` (122) and `ribosomal:RiPP:Lanthipeptide` (81). No table from that vocabulary to chemical classes ships with the database or is known upstream, so Chemical Classification maps nothing and infers nothing: the value is the string, or `null`.

`null` has these causes, and every one is written down (`null` with no explanation never happens):
- **The BGC has no MIBiG hit**: `metadata.mibig_chemical_class_reason` is `no MIBiG hit`.
- **The hit may not name the BGC (T503, board decision 56)**: a hit propagates a class only when the BGC Mining consolidation's rule lets it name the BGC (`consolidation/mibig_label.py`; data dictionary §5). A top hit whose `label_eligible` is `false` (a reference of too few genes, no core gene of the BGC hit, too small a share of the genes of the BGC's core extent paired, or too small a one-to-one share of the reference matched; it is `known_cluster` `weak_similarity`) is kept as evidence and gives **no** class: the reason reads `the MIBiG top hit <accession> (<description>) may not name this BGC (<label_reason>: <each failed check in words> (<check>); ...); it is kept as evidence and gives no class (board decision 56)`, and the class of the hit is not quoted. On *A. fumigatus* Af293 the gliotoxin region's two-gene sesterfisherol hit (`terpene`) no longer gives BGC_044b the class `terpene`. A hit that records no `label_eligible` (a report written before T479) or one the rule could not assess (`null`) is read as it always was: nothing is inferred for it. The class precedence of the roadmap (`known_structure_class` over a backbone rule over `mibig_chemical_class`, T439 / T440) is not part of this.
- **The hit carries no `cluster_type`**: the reason reads `the MIBiG hit <accession> (<method>) carries no cluster_type; no class is inferred from its accession or description`.
- **FunBGCeX's FunBGCs entry (T134)**: FunBGCeX's own "Similar BGC" is an entry of the FunBGCs database, not a MIBiG hit. BGC Mining keeps it in `funbgcs_similar_bgc`, so a FunBGCeX BGC has a `mibig_top_hit` only when the MIBiG search ranked one (its `cluster_type` is then the class, like any other hit); otherwise the reason is `no MIBiG hit`. A report written before T134 holds the entry in `mibig_top_hit`; it is recognised by its `FBGC#####` / `FPROT#####` accession, gives no class, and the reason says what it is: `the entry <accession> (upstream:funbgcex@<version>) in mibig_top_hit is a FunBGCs-database entry (FunBGCeX's Similar BGC, stored there by a report written before T134), not a MIBiG hit; no class is inferred from it`. On real Af293 (FunBGCeX + icsbgc, 57 BGCs) the old report classified 0 BGCs by MIBiG class (43 reasons naming FunBGCs entries, 14 `no MIBiG hit`), and the same sample consolidated again classifies 27 (`NRPS:Type I` 10, `PKS` 8, `terpene` 3, `PKS:Iterative type I` 2, and one each of `PKS:Iterative type I+terpene:Sesquiterpene`, `other:other`, `ribosomal:RiPP`, `terpene+saccharide`), the other 30 `no MIBiG hit`.
- **A Chemical Structure input whose hit could not be read**: a Chemical Structure report holds no MIBiG field and names its BGCs only by id, so Chemical Classification joins each hit from the sample's BGC Mining report (`consolidated/fungi_bgc_consolidated.json`) by `consolidated_id`, the report it already reads for the region lookup (§2.7). When that report is absent, unreadable, holds no entry for the BGC or holds a `mibig_top_hit` that is not an object, the reason reads `MIBiG hit not read: <why>` and the same text is one entry of the report's `metadata.mibig_chemical_class_warnings` (`{stage: "mibig-class", bgc_id, message}`, also logged at WARNING level). A consolidated-report input carries its hits and never needs the join.

The report's `metadata.mibig_chemical_class_classified` counts the BGCs that got a class. Bioactivity & Properties does not read this field: its `metadata.consensus_class` is the BGC Mining consensus class, never a MIBiG string (T106). Reports written before T106 hold `null` for every BGC: Chemical Classification then looked for two keys no producer writes.

### 2.3 NPClassifier natural-product taxonomy (`npclassifier_pathway` / `_superclass` / `_class`)
**NPClassifier** (Kim et al., *J. Nat. Prod.* 2021, 84(11): 2795–2807, [DOI: 10.1021/acs.jnatprod.1c00399](https://doi.org/10.1021/acs.jnatprod.1c00399)) is a deep-neural-network classifier of natural products into the three-level ontology *Pathway → Superclass → Class* plus a glycoside flag. Its upstream code ([mwang87/NP-Classifier](https://github.com/mwang87/NP-Classifier), MIT) is what GNPS2 serves at `https://npclassifier.gnps2.org`. Since T191 FunSuite runs that code **locally**, as it runs BGC-MAC, MASPR and the other wrapped tools: `funsuite setup --tools npclassifier` clones upstream at the pinned commit `78e52f1` into `third_party/npclassifier` (`FUNSUITE_NPCLASSIFIER_DIR`), downloads the three Keras models its `get_models.sh` names from Zenodo record 5068687 and builds the helper environment `funsuite-npclassifier`; `NPClassifierDriver` (`src/funsuite_bgc_np/npclassifier.py`) then starts one process of that environment per run. Nothing of upstream is copied or re-implemented in this repository, and no `npclassifier_*` value is computed by FunSuite: each is a field of the dictionary upstream's own function returned.

**What is called.** `app.py`'s `/classify` route calls `_process_full_classification(smiles)`, which calls `classify_structure(smiles)`: `Classifier/fingerprint_handler.calculate_fingerprint` (RDKit Morgan counts of radius 0 to 2 as a 2048-bit and a 4096-bit input), `_isglycoside`, the three models thresholded at 0.3 (superclass), 0.1 (class) and 0.5 (pathway), the class → pathway hierarchy of `Classifier/dict/index_v1.json` and `Classifier/prediction_voting.vote_classification`, and answers `{"class_results", "superclass_results", "pathway_results", "isglycoside"}`. `src/funsuite_bgc_np/npclassifier_driver.py` is a file run by path (`python -I`, `request.json` → `response.json`, the standard library plus upstream's modules, as `maspr_driver.py`): it imports `app` from the clone, loads the three models once and calls that function on every SMILES; an exception upstream raises on a SMILES (an unparseable one ends in RDKit's `ArgumentError` from `AddHs(None)`) is returned as data about that SMILES, any other failure ends the batch with a non-zero exit status.

**What upstream's deployment provides, and what stands in for it.** Upstream's service is two containers: Flask/Dash plus TensorFlow Serving. `classify_structure` posts the fingerprint to `http://npclassifier-tf-server:8501/v1/models/<SUPERCLASS|CLASS|PATHWAY>:predict`, and `app.py` opens an SQLite cache at `/data/database.db` when it is imported. A host install has neither, so the driver provides exactly two stand-ins and nothing else: (1) the name `requests` in upstream's module is replaced by `ModelServer`, which answers those three endpoints from the Keras models (`tf.keras.models.load_model` of the `NP_classifier_*_V1.hdf5` files, the call upstream's `convert_keras_to_tf.py` makes before it exports the SavedModels TensorFlow Serving serves) and returns the `{"predictions": ...}` JSON TensorFlow Serving returns; it raises on any other URL, so nothing the driver does can leave the process; (2) `models` (the cache) is registered as an empty module, so every SMILES is classified by the models. The fingerprint, the glycoside rule, the thresholds, the hierarchy, the vote and the messages are upstream's, run unmodified.

**No service, no network, no cache.** There is no HTTP, no port, no endpoint, no request spacing and no answer cache: the answer of a SMILES is a function of the pinned code and models. The options of the REST call (`--npclassifier-endpoint`, `-timeout`, `-retries`, `-rate`, `-cache-dir`, and `--endpoint` ... `--cache-dir` of `funsuite npclassifier`) and the `npclassifier:` keys `endpoint`, `timeout_s`, `max_retries`, `requests_per_second`, `cache_dir` were removed: a command line exits 2 and a workflow stops when it is parsed, naming `funsuite setup --tools npclassifier` and `--timeout-min` (`timeouts.chemical_classification` inside Chemical Classification, `timeouts.npclassifier` for the standalone command). `--skip-npclassifier` and `npclassifier.enabled: false` stay.

**What the record holds.** Upstream answers lists (a hybrid compound may belong to two pathways). The schema fields `npclassifier_pathway`, `npclassifier_superclass` and `npclassifier_class` are the `"; "`-joined scalar form (`null` when the list is empty), and `metadata.npclassifier` keeps the verbatim answer: `smiles`, `pathway_results`, `superclass_results`, `class_results`, `isglycoside`, `upstream_commit`, `model_record` (`zenodo-5068687`), `models` (the three files), `tensorflow` and `method` (`upstream:npclassifier@<commit>-zenodo-5068687`). The label is the pinned code and the model record, not a retrieval date as it was for the service. Only `predicted_structure_smiles` is classified; cyclic-variant SMILES are not. Reports written before T191 carry `endpoint`, `retrieved_at` and `from_cache` in `metadata.npclassifier` and a date in the label (`upstream:npclassifier@2026-09-23`); they load unchanged.

**When the fields are `null`.** The BGC has no predicted SMILES, the structure is partial (a SMILES with a wildcard atom, §2.4b: it is not given to upstream and `metadata.withheld.npclassifier` says why), `--skip-npclassifier` was given (nothing runs, `metadata.npclassifier_skipped = true`), upstream raised on that SMILES (its exception text is the message), or the driver failed as a whole (it cannot start, crashes or writes no answer: every SMILES of the run gets that reason). In every case `metadata.provenance.npclassifier = not_computed`; a failure is one entry `{stage: "npclassifier", smiles, message}` of the report's `metadata.npclassifier_warnings` (no `attempts` and no `http_status`: there is no HTTP), logged at WARNING level, and the record of each BGC that has no answer carries its own reason (`metadata.npclassifier_error`, §2.4c). A run past its time limit is killed and the command fails (`timeouts.chemical_classification`, T88). No value is ever derived from the consensus class or from another BGC.

**Pre-flight.** `npclassifier` is a `check_tool_health` tool (`required_tools_for_step("chemical_classification")` = `npclassifier`, `classyfire`, plus `bgc_mac_map` with `--bgc-mac`) that verifies, offline: the clone (every source file, `HEAD` at the pinned commit, `app.py` read as text to confirm it defines what the driver calls and the three endpoints it answers), the three models (size and sha256, every time), the helper environment named by `FUNSUITE_NPCLASSIFIER_ENV` (strict: its interpreter and the packages `app.py` imports, probed in it) and `rdkit` in the running environment (the wildcard rule counts atoms with it). Nothing is downloaded, built or loaded; a missing piece fails the CLI, the web runner and the Snakemake `onstart` gate naming `funsuite setup --tools npclassifier` (and `FUNSUITE_NPCLASSIFIER_DIR` when that variable chose the directory).

### 2.3b How the local run was checked against the service, and why the environment is pinned as it is (T191)
Measured on 2026-10-06 (macOS arm64, CPU) against the live GNPS2 service, through the REST client of `origin/main` `5f18d65` at one request per second:

| Question | Result |
| :--- | :--- |
| 71 SMILES (68 natural products and simple compounds, the 3 whole structures of the demo report), pathway / superclass / class lists (order included) and glycoside flag, service vs the local driver (RDKit 2021.03.5, TensorFlow 2.10) | **71 of 71 identical**, through `funsuite npclassifier`; the same file is `tests/fixtures/npclassifier/` and `tests/test_npclassifier_real.py` |
| The 3 whole SMILES of the demo report `NC_007199.1`, the service's recorded answers vs `funsuite chemical-classification` | 3 of 3 identical; the two wildcard SMILES the demo report also classified were recorded before T113 and are withheld by the current code (§2.4b), not by this change |
| An unparseable SMILES (`not-a-smiles`) | the service answered HTTP 500; upstream's function raises RDKit's `ArgumentError: Python argument types in rdkit.Chem.rdmolops.AddHs(NoneType) did not match C++ signature ...`, recorded as that SMILES's `npclassifier_error` |
| The same 71 SMILES with RDKit 2024.03.6 and TensorFlow 2.15 (what a current conda-forge solve gives) | **0 of 71** identical: the models answer "Alkaloids" for almost everything |
| 400 NPAtlas compounds with the NPClassifier labels of upstream's `training/Data/(classified)NPATLAS_DB.xlsx` (written by an earlier model and ontology version, so not an exact oracle: renamed labels such as `Spingolipids` → `Sphingolipids`) | pathway 358, superclass 322, class 306, glycoside 380 of 400 agree; shown for context |
| Network | the whole command (`funsuite npclassifier` and `funsuite chemical-classification`) run under `sandbox-exec -p '(version 1)(allow default)(deny network*)'` (a control `curl` cannot resolve a host, a control Python socket gets `PermissionError`): the same 71 answers, in 4.9 s warm |

**Why RDKit 2021.03.5.** The models read the Morgan fingerprint that `calculate_fingerprint` builds, and upstream's own `Dockerfile` pins RDKit 2019.09.3. The Morgan environments RDKit counts for the same molecule changed during the 2021.09 series: for the 73 SMILES of the check, RDKit 2019.09.1, 2019.09.2, 2020.03.1, 2020.03.6, 2020.09.5, 2021.03.1, 2021.03.5 and 2021.09.1 give exactly the fingerprints of 2019.09.3, and 2021.09.5, 2022.03.5 and 2024.03.6 give different ones for all 73 (about two more formula bits, different counts). 2021.03.5 is the newest tested release that conda-forge also builds for osx-arm64 (it starts at 2021.03.1) and that solves with a TensorFlow that loads the models on osx-arm64, linux-64 and osx-64. TensorFlow 2.10 is the newest that solves beside RDKit 2021.03.5 (boost 1.74); the service uses TensorFlow Serving 2.3.0 on SavedModels converted from the same files. The result is native on Apple silicon, with no Rosetta.

**Platforms.** Built and run: osx-arm64 (environment 1.9 GB, models 0.8 GB on disk, 0.73 GB downloaded; the real `bootstrap_npclassifier` took 203 s on this connection). Solved but not run: linux-64 (214 packages, with `CONDA_OVERRIDE_GLIBC` when solving from macOS) and osx-64. Not run anywhere: CUDA (the spec pins the CPU build; upstream sets `CUDA_VISIBLE_DEVICES=-1` for the same reason) and the web path end to end.

### 2.4 ClassyFire ChemOnt taxonomy (`classyfire_kingdom` / `_superclass` / `_class` / `_subclass`)
**ClassyFire** (Djoumbou Feunang et al., *J. Cheminform.* 2016, 8:61, [DOI: 10.1186/s13321-016-0174-y](https://doi.org/10.1186/s13321-016-0174-y)) is the Wishart lab's rule-based structural classifier over the ChemOnt ontology (*Kingdom → Superclass → Class → Subclass → … → direct parent*, every node with a `CHEMONTID:0000000` identifier). It is served at [http://classyfire.wishartlab.com](http://classyfire.wishartlab.com) (API documentation and Ruby client: [bitbucket.org/wishartlab/classyfire_api](https://bitbucket.org/wishartlab/classyfire_api)); the Fiehn lab mirrors its entity classifications over HTTPS at [https://cfb.fiehnlab.ucdavis.edu](https://cfb.fiehnlab.ucdavis.edu) ("ClassyFire Batch", a database cache of the origin's answers for InChIKeys). FunSuite only calls those services (`ClassyFireClient` in `src/funsuite_bgc_np/classyfire.py`, T39): no ChemOnt node, rule or ontology lives in this repository, so every `classyfire_*` value was returned by ClassyFire together with its `chemont_id` and `classification_version`.

**Request/answer contract, verified live and against the upstream API documentation on 2026-09-23:**
- The structure key is the standard InChIKey, computed with RDKit (`Chem.MolToInchiKey`) from the Chemical Structure `predicted_structure_smiles`. A SMILES RDKit cannot parse is a failure without any request (`attempts: 0`; message `RDKit could not parse the SMILES`), and so is one RDKit parses but InChI cannot encode (message `RDKit parsed the SMILES but InChI gave no valid InChIKey`). An InChI has no wildcard atom, so a SMILES with one has no InChIKey: it is withheld before any of this (§2.8), never reported as a parse error (before T113 it was: the message said RDKit could not parse a SMILES it had parsed).
- `GET {mirror}/entities/{InChIKey}.json` (default `https://cfb.fiehnlab.ucdavis.edu`) answers `200` `application/json` with the entity: `inchikey` (`"InChIKey=…"`), `smiles`, `classification_version` (`"2.1"`), `kingdom` / `superclass` / `class` / `subclass` / `direct_parent` (each `{name, description, chemont_id, url}` or `null` below the deepest assigned level), `intermediate_nodes`, `alternative_parents`, `molecular_framework`, `substituents`, `ancestors`, `description`, `predicted_chebi_terms`, `predicted_lipidmaps_terms`, `external_descriptors`. **A miss on the mirror is HTTP 200** with the body `{"_id": "<key>", "error": "Not Found", "status": 404}`, so the client inspects the body, not only the status. The mirror forwards a miss to the origin and relays the origin's errors in the same wrapper (a rate-limited origin gives HTTP `429` with `{"error": "<origin JSON>", "status": "429"}`).
- `GET {endpoint}/entities/{InChIKey}.json` (default `http://classyfire.wishartlab.com`; the origin refuses HTTPS) returns the same entity JSON; a miss is HTTP `404` `{"status": 404, "error": "Not Found"}`.
- **The mirror answers the entity of the structure WITHOUT its stereochemistry for a stereo InChIKey (T462, verified live on 2026-10-28; board decision 57).** Asked for `VDMMFAOUINDEGC-UFBFGSQYSA-N` (cyclo-Ala-Trp, BGC_015 of the Af293 run) and `LSGOTAXPWMCUCK-RYUDHWBXSA-N` (cyclo-Pro-Tyr, BGC_018), the mirror answered HTTP `200` with the entity of `VDMMFAOUINDEGC-UHFFFAOYSA-N` / `LSGOTAXPWMCUCK-UHFFFAOYSA-N` (same first block, the standard stereo-free second block `UHFFFAOYSA`, a stereo-free SMILES, `_id` the flat key: it keeps one entity per skeleton), with the same kingdom, superclass, class, subclass and direct parent as the origin's entity of the stereo key. The origin answered the first stereo key with the entity of exactly that key. Until T462 the client refused such an answer (`ClassyFire answered entity X to a request for Y`), and ClassyFire classified 0 of the 4 structures of the run (audit C19). It now **accepts that one case, flagged**, and nothing else: an answer whose key has the same first block, the second block `UHFFFAOYSA` and the same third block as the key asked for (and, with RDKit's keys, is the structure's own stereo-free InChIKey, so a charged or isotope-labelled structure is never matched to a neutral entity) is a `stereo_free_inchikey` match; the entity of any other key stays refused. A stereo-free answer does not end the lookup: the next host is asked, because an exact entity (`exact_inchikey`) is better when one holds it, and the stereo-free one is taken only when none does (then no query is submitted). The record (`metadata.classyfire`) and the cache entry keep `inchikey` (asked), `entity_inchikey` (answered) and `matched_on`; `method` and T452's response hash are unchanged, and the step status counts the answer as answered and says so (`caveat`).
- When neither host holds the structure and `submit_queries` is on, `POST {endpoint}/queries.json` with the JSON body `{"label": "funsuite-bgc-np", "query_input": "<SMILES>", "query_type": "STRUCTURE"}` (the Ruby client's `submit_query`) answers JSON with the query `id`; `GET {endpoint}/queries/{id}.json` answers `{id, label, classification_status, number_of_elements, number_of_pages, invalid_entities: [...], entities: [entity + identifier]}` and is polled every `poll_interval_s` (10 s) until `classification_status` is `"Done"` or `poll_timeout_s` (600 s) has passed; the entity whose `inchikey` is the requested one is taken. The query document shape was verified live on an existing query. **The submission itself is unverified against a live acceptance:** on 2026-09-23 the origin answered HTTP `500` `{"status": 500, "error": "Internal Server Error"}` to every submission (JSON body to `/queries` and `/queries.json`; a form body gets `400`). After a submission fails without an answer or with a `5xx` / `429` after the bounded retries, the client stops submitting for the rest of the run and reports the remaining unknown structures as `not submitted`; `submit_queries: false` / `--classyfire-lookup-only` never submits. (`/queries/{id}/status.json` returns the bare word `Done`, not JSON, and is not used.)
- Rate limit, stated by the origin's own `429` answer: *"You are allowed 12 POST requests per minute and 10 GET requests per second in order to ensure a fair usage of this shared resource."* (The API README and the Ruby client give no figure; the client sleeps 20 s between two chunk submissions.) FunSuite spaces every request at `requests_per_second` (default 1/s), keeps two submissions 5 s apart, retries a `429` with back-off like a `5xx` (1 s / 2 s / 4 s, `max_retries` attempts), identifies itself with a `User-Agent`, and looks each structure up once: every answer is cached under `cache_dir` (default `~/.funsuite/classyfire/cache`, one JSON file per InChIKey, written atomically so concurrent Snakemake jobs can share it). Misses and failures are never cached. A host that never answers (transport error on every attempt) is skipped for the rest of the run; when every host is down the remaining uncached SMILES are reported as `not attempted` (`attempts: 0`).

**What the record holds.** `classyfire_kingdom`, `classyfire_superclass`, `classyfire_class` and `classyfire_subclass` are the ChemOnt label names exactly as returned (`null` below the deepest level ClassyFire assigned). `metadata.classyfire` keeps the verbatim answer: `smiles` (the one FunSuite asked about), `inchikey` (the key asked for), `entity_inchikey` (the key of the entity that answered) and `matched_on` (T462: `exact_inchikey` or `stereo_free_inchikey`; absent in a report or cache entry written before T462: *not recorded*, never inferred), `classification_version`, `kingdom` / `superclass` / `class` / `subclass` / `direct_parent` as `{name, chemont_id}` or `null`, `intermediate_nodes` and `alternative_parents` (lists of `{name, chemont_id}`), `molecular_framework`, `substituents`, `description`, `entity_smiles` (ClassyFire's own representation), `source` (the host that answered), `via` (`"entity"` lookup or `"query"` submission), `retrieved_at`, `from_cache`, `method`. The provenance label is `upstream:classyfire@<classification_version>`, `upstream:classyfire@2.1` today. Only `predicted_structure_smiles` is looked up; cyclic-variant SMILES are not.

**A class of the compound without stereochemistry (T462).** When `matched_on` is `stereo_free_inchikey` the four labels are ClassyFire's class of the compound without stereochemistry. The report counts those records in `metadata.classyfire_stereo_free`, the TSV says it in its last column (`classyfire_matched_on`), and every place the web shows a ClassyFire class says it in one sentence: *ClassyFire's class of the compound without stereochemistry (the service has no entry for this stereoisomer)* (the Chemical Classification tab of a BGC, the molecule gallery when it prints ClassyFire's class, and, in the step's status, the tool's `caveat`).

Live example (aspirin, `CC(=O)Oc1ccccc1C(=O)O`, InChIKey `BSYNRYMUTXBXSQ-UHFFFAOYSA-N`, mirror answer of 2026-09-23): kingdom *Organic compounds* `CHEMONTID:0000000` → superclass *Benzenoids* `CHEMONTID:0002448` → class *Benzene and substituted derivatives* `CHEMONTID:0002279` → subclass *Benzoic acids and derivatives* `CHEMONTID:0000176` → direct parent *Acylsalicylic acids* `CHEMONTID:0004577`, `classification_version` `2.1`.

**When the fields are `null`.** The BGC has no predicted SMILES (nothing is sent), the structure is partial (a SMILES with a wildcard atom, §2.8: it is neither looked up nor submitted, and `metadata.withheld.classyfire` says why), `--skip-classyfire` was given (nothing is sent, `metadata.classyfire_skipped = true`), RDKit cannot parse the SMILES, neither host holds the structure and no query could be submitted or accepted (the usual outcome for a novel predicted structure while the origin refuses submissions), ClassyFire holds the entity without a classification, or the service failed after the bounded retries. In every case `metadata.provenance.classyfire = not_computed`; the reason is one entry `{stage: "classyfire", smiles, inchikey, message, attempts, http_status}` of the report's `metadata.classyfire_warnings`, logged at WARNING level, and the record of each BGC that has no answer carries its own reason (`metadata.classyfire_error`, §2.4c). No value is ever derived from the consensus class or from another BGC.

**Pre-flight.** `classyfire` is a `check_tool_health` tool (`required_tools_for_step("chemical_classification")` = `npclassifier`, `classyfire`, plus `bgc_mac_map` with `--bgc-mac` and `chamois` with `--chamois`). Nothing is installed locally: the gate verifies that `rdkit` is importable, that the configured mirror / origin are `http(s)` URLs with a host, and that the cache directory (or its nearest existing parent) is writable; the network is never touched before the run. `funsuite setup` (installation, where network access is allowed) probes both hosts once with the aspirin InChIKey and reports whether they answer; an unreachable host is reported, not treated as an installation failure. `funsuite chemical-classification` checks the `--classyfire-*` flags actually given.

### 2.4b Partial structures: a wildcard atom is never sent (T113, decision 19)
Chemical Structure flags a SMILES with a wildcard (dummy) atom, which RAIChU draws for an unassigned module, as `structure_completeness.status = "partial"` (Chemical Structure guide §4.4 item 6): it is a fragment, not a compound. Chemical Classification **keeps the SMILES in the record and copies the flag, and gives it to neither NP-Classifier nor ClassyFire**:
- `classyfire_*` and `npclassifier_*` stay `null` (`not_computed`), `metadata.withheld` holds `{"classyfire": reason, "npclassifier": reason}` (each only for a tool the run did not skip; the reason reads `incomplete structure: the SMILES has <n> wildcard atom(s) (`*`), so it is a fragment and not a whole compound`), and no run or request is made, not even a cache read.
- It is not a service failure: it is in neither `*_unique_smiles` nor `*_warnings` (the driver and the client also return it, if called directly, as a failure with `withheld: true`, so `funsuite npclassifier --smiles 'OC(=O)C[*]'` starts no process and `funsuite classyfire` makes no request). The report counts them: `metadata.structures_partial`, `npclassifier_withheld`, `classyfire_withheld`; `raichu_structures_classified` counts whole structures only. The web tool cards say "N partial structure(s) withheld (wildcard atom, not classified / nothing sent)" and the Chemical Classification tab shows "ClassyFire/NPClassifier was not asked: <reason>".
- BGC-MAC and CHAMOIS read the region GenBank file, not the SMILES, and are unaffected; the MIBiG-hit and rule-based classes too.
- **Older reports.** A Chemical Structure report written before T113 has no flag, and a consolidated report may hold a wildcard SMILES too. Chemical Classification never assumes a record without the flag is whole: when a service is going to be asked it checks each SMILES itself with RDKit (an atom of atomic number 0), honours a `partial` flag as written, and re-checks a `complete` one, so a wildcard SMILES from an older file is withheld and the record Chemical Classification writes carries the flag (`toolkit: rdkit@<version>`, `unassigned_modules: []`). With both services skipped nothing would be asked, so no check runs and the input flag is only copied. Reading an older file never rewrites it.

### 2.4c Why a BGC has no ClassyFire or NPClassifier answer (T141)
The report-level `metadata.classyfire_warnings` / `npclassifier_warnings` hold the reason per SMILES, but the web app merges only each BGC's own record into its dataset, so a view of one BGC could only say "no answer: the BGC has no SMILES, the service was skipped, or it failed". Chemical Classification therefore writes the reason into the record it concerns, as it does for CHAMOIS (`metadata.chamois_error`):
- `metadata.classyfire_error` / `metadata.npclassifier_error` (string), in this order: `skipped (--skip-classyfire, or classyfire.enabled: false in the config)` (likewise `npclassifier`) when the run skipped the tool; nothing when the structure was withheld as partial (`metadata.withheld`, §2.4b, already holds that reason) or the service answered; `no predicted SMILES`; else the `message` of that SMILES's warning, verbatim, with `metadata.classyfire_http_status` (integer) when the failure had an HTTP status (NP-Classifier has none since T191: its message is upstream's own exception text, e.g. `upstream NP-Classifier raised on this SMILES: ArgumentError: ...`; an older report may still carry `npclassifier_http_status`). The text is the warning's, so the examples below are what a real run records (Af293 chromosome 6, 2026-09-30, the origin refusing query submissions): `ClassyFire gave no usable answer for query submission for CPSVWVTUVUONCH-WHFBIAKZSA-N after 3 attempt(s): HTTP 500 from ClassyFire ... (the service is overloaded or its classifier back end is down)` with `classyfire_http_status: 500`, and `no ClassyFire entity for InChIKey JCZRHHKOTGOEJF-ZCNNSNEGSA-N; not submitted: query submission at http://classyfire.wishartlab.com is unavailable (...)` (no status: nothing was attempted).
- A SMILES with no warning and no answer gets no key (the clients report every failure, so this does not happen; nothing is invented). A record the service answered has neither key. **A report written before T141 has neither key and still loads and renders unchanged**: the Chemical Classification tab then says the record gives no reason. Re-run `funsuite chemical-classification` on the sample to add them (a ClassyFire lookup that failed is not cached, so it is asked again unless `--classyfire-lookup-only` or `--skip-classyfire` is given).
- `metadata.bgc_mac_requested` and `metadata.bgc_mac_error` (T429, T455), for BGC-MAC, a BGC-level tool that runs for every route (so no `metadata.withheld` entry explains its absence, and the report-level `bgc_mac_warnings` is not in the dataset the web loads). BGC-MAC is opt-in (decision 55): `bgc_mac_requested` is `false` on every record of a run that did not ask for it and `bgc_mac_error` is the producer's own word for a tool the run did not run, which always starts `skipped (`: `skipped (BGC-MAC is opt-in: --bgc-mac not given)`, or `skipped (--skip-bgc-mac)` when the run was given that accepted no-op flag; a reader tells "not asked" from "failed" by that prefix alone. For a run that asked for it, `bgc_mac_error` is the report's own `bgc_mac_warnings` text for this BGC (`"; "`-joined when it has several, e.g. `no region GenBank file located by its coordinates: ...`), else the run-wide warning (`BGC-MAC not run: ...`, `BGC-MAC driver failed: ...`). A record BGC-MAC classified has no key; a BGC with no warning and no prediction gets none (nothing is invented). A report written before T429 has none. The web shows none of it (decision 55).
- The Chemical Classification tab of a BGC shows the recorded text (and the status) in place of the generic sentence, in the same card as the `incomplete structure` reason of a withheld structure.

### 2.4d The Chemical Structure route: carried, not judged; which tools run on which route (T230, decisions D1 and D14)
Chemical Structure gives every BGC a route (`A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW`, `SKIP`; [Chemical Structure guide](chemical_structure.md), [design](chemical_structure_routing.md)). Chemical Classification **copies** three fields from the Chemical Structure record it reads into its own record, and judges nothing:
- `structure_route` (the locus route), `structure_source` (`assembled` when RAIChU assembled the SMILES, else `none`) and `structure_route_reason` (the entry of Chemical Structure's `route_reasons` that decided the route, unchanged: `code`, `gate`, `core`, `message`). They are `null` for a Chemical Structure report written before the route existed (T228, T233): a route is never inferred, never taken from `tractability_tier`, and `metadata.route_counts` then reads `{"not_recorded": N}`. The reason is the first entry of `route_reasons` that explains the route (T240, `structure_routing.deciding_reason`, the notion the Chemical Structure `metadata.reason` of a bypassed record is worded from): the entries that only record a fact or a flag (`integrity_not_assessed`, `iterative_risk_unknown`, `tailoring_not_modelled`, `excluded_from_roll_up`, `class_vote_noted`, `tool_disagreement`, `metallophore_component`, and the gate-6 `class_vote_conflict` flag beside a route the class decided) are skipped, and a `class_route` line counts only when it ends in the locus route, so a mixed locus names the class line of the core that gave it its route. When nothing explains the route the first entry is carried. T230 carried the first entry, which was a locus-level fact on 9 of the 116 BGCs of the author's host (and a lower-route core's class line on 3 mixed loci more); a report written by that build keeps it. The Chemical Structure record's `route_reasons` is the full list ([data dictionary §9.A](data_dictionary.md)).
- The TSV appends `structure_route` and `structure_source` as its last two columns (§3.2); `N/A` for an older report.

**Two kinds of tool, one rule each.** *Compound-level* tools classify a structure: NP-Classifier and ClassyFire. They run **only on a non-empty, non-partial SMILES** (`tool_scope.reaches_compound_tools`, one function the whole step uses; T113, decision 19). *BGC-level* tools need no structure: BGC-MAC, CHAMOIS, the MIBiG-hit class and the FunSuite rule-based class. They run for **every route, `SKIP` included** (decision D14): a locus Chemical Structure skipped is still scored by BGC-MAC on its region GenBank file, still gets its MIBiG class and rule class, and gets CHAMOIS when asked. The route is not an input of either rule, so it adds and removes nothing that is scored: a record that holds a SMILES is classified by the SMILES rule alone, whatever its route says.

**Why the compound-level values of a route are empty.** Since T233 only an `A_ASSEMBLE` locus holds a SMILES (on the 116 BGCs of the author's host, 1 of 116: demo BGC_008). For every other known route `npclassifier_*` and `classyfire_*` are `null` (`not_computed`), no run or request is made, and `metadata.withheld` holds `{"npclassifier": reason, "classyfire": reason}` with the reason `route <name>: no structure is predicted for this route` (each only for a tool the run did not skip, as for a partial structure, §2.4b). A reader of the table can tell "this BGC has no structure by design" from "the SMILES was withheld" (`incomplete structure: ...`) and from "the service failed" (`metadata.<service>_error`). As for a partial structure the reason is **not repeated** in `metadata.<service>_error`; a report written before this change holds `no predicted SMILES` there for these records, a new one holds the route reason in `metadata.withheld` only. An `A_ASSEMBLE` locus that has no SMILES (RAIChU gave none) gets no route reason (the route does not explain that) and keeps `no predicted SMILES`.

**Counters.** `metadata.route_counts` (`{route: BGCs}`), `metadata.route_withheld` (`{"npclassifier": n, "classyfire": n}`: the BGCs whose service was not asked because their route holds no structure). `structures_partial`, `npclassifier_withheld` and `classyfire_withheld` keep their meaning (a wildcard atom): the CLI and the web runner print them as "partial structure(s) withheld", so route-withheld records are counted apart.

### 2.4e The genes a BGC is read from: the core extent follows Chemical Structure (T443 part b, board decision 56)

BGC Mining records for each BGC an envelope (the union of every prediction) and a core extent (`docs/bgc_mining.md` §4.2.2); Chemical Structure reads the core by default (`--gene-scope`, `docs/chemical_structure.md` §4.13) and records what each BGC read in `metadata.gene_scope`. The SMILES-based labels here (ClassyFire, NP-Classifier) classify the structure Chemical Structure predicted from those genes, so they follow its scope with no option of their own. **BGC-MAC and CHAMOIS read the region GenBank of the BGC's envelope** (the slice `consolidated/clusters/<id>.gbk` or an antiSMASH region): this part of T443 cuts no GenBank to the core's extent, which a core with several runs would need to be split first (card T470). The MIBiG hit class and the rule-based class are the consensus class's, which is the envelope's.

### 2.4f The curated compounds: each is classified, the BGC class follows the set (T603, board decision 68 D-C1 and D-C5)

Chemical Classification runs on the **structure of record** (T602: `funsuite curated-join`, `chemical_structure/structure_of_record.json`, `docs/pipeline_five_steps.md` §5.2). For a BGC whose structure of record is `curated` (an S1 match with a structure) or `curated_analogue` (S2) the step classifies **each curated compound** of the join and writes one `CuratedCompoundClassification` per compound (`curated_compounds`, data dictionary §1.A2):

- **NP-Classifier**, run locally (one driver process, the same one as for the predicted scaffolds); **ClassyFire**, with T462's stereo-free rule (`metadata.classyfire.matched_on`); and the **backbone rule class** (`funsuite_rule_based_class`: it reads the BGC's consensus class, not a structure, so it is the BGC's, repeated on each compound so a record reads alone). Every compound carries its `structure_origin` (`curated:mibig:BGC0003307`, `curated:pubchem_name:FBGC00189`) and MIBiG's own classes of it as `curated_classes` (`curated_class`), **beside** the tools' answers, never overwritten by them.
- **A curated compound's structure is sent to ClassyFire.** It is a known, published compound (the structure of a compound a paper reports), so this is no leak of a prediction; the **predicted** scaffold of a curated BGC is not sent (D-C1, T602). A compound whose structure has a wildcard atom (T113) is listed and never scored (`metadata.withheld`).
- **The BGC's class is the set** (D-C5 A: no headline compound): `class_set` holds, per vocabulary (`npclassifier_pathway`, `npclassifier_class`, `classyfire_class`, `curated_class`), the sorted distinct labels over the compounds that answer in it, `class_disagreement` is `true` when, in some vocabulary, two answering compounds have different label sets (`disagreement_in` names them). Nothing is voted. BGC_008 (fumiquinazolines) has three compound records.
- **The superseded prediction** is classified locally (NP-Classifier only) for the benchmark of the structure engine and its classes are in `predicted_benchmark` alone; the BGC's own `npclassifier_*` and `classyfire_*` fields are `null` for it (`metadata.withheld` says why). On NC_007199.1 BGC_007a's class is gliotoxin's, and the predicted Phe-Trp-Ser peptide's ("Cyclic peptides; Dipeptides; ...") appears only there.
- **`mibig_chemical_class` is MIBiG's class of the donor**, not KnownClusterBlast's: the `class:subclass` strings of `biosynthesis.classes` of the MIBiG entry of the BGC's best curated match record when it is **S1 or S2** (`; `-joined; `metadata.mibig_chemical_class_entry` names the entry). It is `null`, with the reason in `metadata.mibig_chemical_class_reason`, when the donor is S3 or S4 (not the same cluster), when it is FunBGCs-only (FunBGCs records no class) or when the entry records none. KnownClusterBlast's own `cluster_type` of the top hit stays as `kcb_cluster_type`. A run with **no join** (BGC Annotate never ran) keeps T106's meaning (the KnownClusterBlast `cluster_type`), said by `metadata.mibig_chemical_class_source` (`kcb_cluster_type`; `mibig_biosynthesis_classes` otherwise).
- The decision-56 precedence (a known structure's class, then the backbone rule class, then KnownClusterBlast's) is what a reader sees: `class_set` / `curated_compounds`, then `funsuite_rule_based_class`, then `kcb_cluster_type`; no field merges them.

The step status (T452) is unchanged: it counts the BGC-level NP-Classifier and ClassyFire answers; the report's `metadata.curated_compounds` counts the compounds, the answers of each tool, the BGCs with a disagreement and the benchmarks. The TSV gains `kcb_cluster_type`, `curated_class_set` and `class_disagreement`. Bioactivity & Properties profiles the curated compounds too (T604, `docs/bioactivity_properties.md` §2.4).

### 2.5 Slots that are not computed
`scaffold_family` and `confidence` are `null` in every record and are listed as `not_computed` in `metadata.provenance` (no tool produces them; neither service reports a confidence). Consumers must read them as "not run", not as a value.

### 2.6 BGC-MAC (opt-in, CLI and Snakemake only): a secondary opinion (`BgcMacMapRunner`, batch driver)
**BGC-MAC is retired from the web and is opt-in everywhere else (decision 55, T455, the user's decision of 2026-10-23).** A web job never runs it and the web shows nothing of it: no card, chart, column, text or launcher option. `funsuite chemical-classification` and the Snakemake rule run it **only when asked**, and its answer is a **secondary opinion that never sets or overrides a class** (the FunSuite rule-based class, the MIBiG class and the Chemical Structure route read nothing of it). The standalone `funsuite bgc-mac` is unchanged. `funsuite setup` still installs the shared `funsuite-bgc-mac-map` environment and assets, because BGC-MAP (Chemical Structure) runs in them too: opt-in governs running, never installing.

**How to ask.**

| Path | Switch | Off by default |
| :--- | :--- | :--- |
| CLI | `funsuite chemical-classification <sample> --bgc-mac` | yes; `--skip-bgc-mac` is kept as an accepted no-op that says BGC-MAC is now opt-in (with `--bgc-mac` it is a usage error) |
| Snakemake | `chemical_classification.bgc_mac.enabled: true` in the config (passes `--bgc-mac`; also adds `bgc_mac_map` to the `onstart` gate, through `required_tools_for_step("chemical_classification", bgc_mac=True)`) | yes (`enabled: false`) |
| Web | none | the web job passes `bgc_mac=False` and records `metadata.parameters.chemical_classification.bgc_mac.requested = false` |

**Measured correctness (the assessment of 2026-10-23, audit finding CHEM-05; Claude Science M3 and M10).** The `--bgc-mac` help, the run log of every run that asks for it, each record it answers (`bgc_mac_correctness_note`) and this guide quote one text, the constant `bgc_mac_map.BGC_MAC_CORRECTNESS_NOTE`:

> BGC-MAC is a secondary opinion and never sets a class. Measured on the 21 characterised Aspergillus fumigatus Af293 clusters, its class matched the known compound family 6 times, and it called Terpene for 27 of 53 BGCs; its top probability does not predict correctness (correct for 1 of 5 below 0.6, 2 of 10 from 0.6 to 0.8, 3 of 6 at 0.8 or above). It is trained on MIBiG 4.0, so it is in-distribution for any genome with MIBiG entries and no clean evaluation on curated fungal clusters is possible.

| Top probability | Correct on the 21 characterised Af293 clusters |
| :--- | :--- |
| below 0.6 | 1 of 5 |
| 0.6 to 0.8 | 2 of 10 |
| 0.8 or above | 3 of 6 |

The median top probability is 0.71. The agreement of 6 of 21 is 5 of 18 when the three clusters merged into BGC_050 are left out, under a family mapping that credits either member of a hybrid; the rule-based class derived from the consensus backbone agrees for 18 of 20. The training data is named by `third_party/bgc_mac_map/configs/dataset.yaml` (`mibig_json_4.0`, `mibig_gbk_4.0`): every genome with MIBiG entries is in it. Claude Science recommended a secondary opinion with an abstain threshold set only after the core extents of T443 exist, because a threshold named now would be invented; none is applied.

**What a record carries.** When BGC-MAC ran and answered a BGC: `bgc_mac_prediction`, `bgc_mac_probabilities` (upstream's), `bgc_mac_top_probability` (upstream's `confidence`, the probability of the predicted class), `bgc_mac_role = secondary_opinion` and `bgc_mac_correctness_note`; the report says `metadata.bgc_mac = requested`. When it was not asked for: every one of them is `null`, each record says `metadata.bgc_mac_requested = false` with a `bgc_mac_error` that starts `skipped (`, and the report says `metadata.bgc_mac = not_requested` with `metadata.bgc_mac_reason` (how to ask). The TSV carries `bgc_mac_prediction`, `bgc_mac_probabilities` and the last two columns `bgc_mac_top_probability` and `bgc_mac_role`. Reports that carry BGC-MAC values (an older run, or a run that asked for them) load unchanged; the web does not show them.

**BGC-MAP is a different case.** BGC-MAP (Chemical Structure's structure-to-BGC match score) shares this environment and these assets but is a different model, and it stays as it is (the user's decision of 2026-10-28): its score is shown with its training-set caveat, `bgc_mac_map.BGC_MAP_TRAINING_CAVEAT`: BGC-MAP is trained on MIBiG 4.0, which contains *Aspergillus fumigatus* Af293, so a score for that reference genome is in-distribution; its correctness has not been measured (card T441 will). See `docs/chemical_structure.md`.

Integrated into Chemical Classification via `BgcMacMapRunner`, **BGC-MAC** (Biosynthetic Gene Cluster Multi-Attention Classifier; Lu et al., *J. Chem. Inf. Model.* 2026, 66(1): 138–151, [DOI: 10.1021/acs.jcim.5c02082](https://doi.org/10.1021/acs.jcim.5c02082); weights Zenodo [10.5281/zenodo.20688675](https://doi.org/10.5281/zenodo.20688675)) predicts biosynthetic class probabilities across 6 classes (`NRP`, `Other`, `Polyketide`, `RiPP`, `Saccharide`, `Terpene`) from the regional GenBank file. Provenance label: `upstream:bgc-mac@zenodo-20688675`.

**Where it runs (T85).** BGC-MAC's stack (torch, fair-esm, rdkit and the rest of the `ml` / `bgcmac` extras) lives only in conda env `funsuite-bgc-mac-map` (`workflow/envs/bgc_mac_map.yaml`); the root environment, where `funsuite chemical-classification` and the web runner run Chemical Classification, does not carry it. Chemical Classification locates the regional GenBank file of every BGC by its coordinates (see **Region lookup** in §2.7) and classifies them all in one `python -m funsuite_bgc_np.bgc_mac_map_driver` process run with that environment's interpreter (`FUNSUITE_BGC_MAC_MAP_ENV`, which `funsuite setup` stores; unset, the running interpreter, as in the `chemical_classification` rule environment), so the MAC ensemble is loaded once per sample and the proteins of all the regions are embedded together, by a few calls of upstream's own `generate_embedding` (which loads ESM-2 650M on each call, see below), and everything is freed when it exits; a region located for several BGCs (an antiSMASH region and a FunBGCeX BGC inside it) is scored once and its answer given to each. The driver reads a JSON request and writes a JSON answer (per region the runner's result, or the upstream exception); its output lines go to the Chemical Classification log.

**It is the upstream code that runs (T43).** Inside that process, the runner imports the clone `third_party/bgc_mac_map` (or the directory `FUNSUITE_BGC_MAC_MAP_DIR` names, T89) and calls its own functions; FunSuite does not featurise, tokenise or assemble the ensemble itself:
- **Featurisation**: `data_preparation.BGC.Bgc(gbk, database="new").get_enzyme_list()`. A CDS that carries `aSDomain` features contributes its domain translations (one sequence per domain) and a CDS without domains contributes its whole translation. The former FunSuite extractor, which took *all* domains when *any* existed, was deleted. Upstream's parser raises on a CDS without `/translation`; that error is recorded, not hidden.
- **ESM-2 650M embeddings** (T132, decision 24): a call into upstream's own `data_preparation.esm2_emb_cal.generate_embedding(df, esm_ckpt)`; FunSuite keeps no copy of its loop (the line-by-line mirror that T43 wrote was removed because the repository declares no licence, `docs/third_party_licenses.md` §7). The function takes a frame with `BGC_number` and `enzyme_list` columns and the path of the ESM-2 weights; on every call it loads the model strictly with `esm.pretrained.load_model_and_alphabet_local` (the contact-regression head must sit next to the weights, so `funsuite setup` installs both and the runner md5-verifies both before the first call), flattens the proteins of all rows with `Esm_BGC`, embeds consecutive batches of 32 through the alphabet's batch converter, and returns `{BGC_number: [layer-33 first-token vector per protein]}`. The runner calls it unchanged and only chooses its input: the proteins of every region of the sample, in one frame with one row per protein, in the order and the few calls that keep every batch within the memory limit (see *The bound* below). Upstream truncates to 1022 tokens only on CUDA; on CPU the whole protein is embedded, and `esm_truncated_to_1022` in the result says which branch ran (see *Hardware dependence* below). `esm_batching` in the result says whether the sample went through one call in its own order (`upstream`) or its proteins were sorted by length and split into several calls (`length-sorted`).
- **Ensemble**: `experiment.ensemble_utils.generate_ensemblelist` (strict `load_state_dict`, one model per fold, kept on the CPU as upstream does) and `predict_MAC` over `MACDataset` / `MAC_collate_fn`; the ensemble-mean sigmoid is the probability vector (four decimals; upstream's CSV rounds to two).
- **Strict assets**: every checkpoint and both ESM-2 files are md5-verified against the Zenodo records before they are read; a mismatch aborts with a `funsuite setup` instruction. There is no `strict=False` and no fallback loader.
- **Ground truth**: `funsuite bgc-mac <gbk> --upstream-cli` runs `experiment/predict_new.py` unchanged as a subprocess (from `<clone>/experiment`, `--ckpt MAC_default`) and parses its `MAC_<stem>_<timestamp>.csv` (columns `NRP, Other, Polyketdie, RiPP, Saccharide, Terpene`, the typo is upstream's). `tests/fixtures/bgc_mac/` holds a real region and the CSVs upstream wrote for it; `tests/test_bgc_mac_map.py` requires the driver's numbers (and, inside `funsuite-bgc-mac-map`, the runner's) to equal them.
- **No defaults**: a cluster upstream cannot score (no CDS translation), a BGC without a regional GenBank file, a host without the assets, a driver that fails as a whole, or an upstream error yields `bgc_mac_prediction: null`, `bgc_mac_probabilities: null`, `metadata.provenance.bgc_mac: not_computed`, and one entry in the report's `metadata.bgc_mac_warnings` (`{stage, bgc_id, message}`), logged at WARNING level. The former `Other` / `0.0` placeholder and the debug-level skips are gone.

**Memory of the ESM-2 embedding and its bound (T112).** On the CPU upstream embeds whole proteins, in batches of 32 that the alphabet's batch converter pads to the longest protein of the batch, and fair-esm 2.0.0's rotary attention materialises the scores (`bmm`, `masked_fill`, `softmax`: about two float32 `20 heads x T x T` matrices per protein, `T` the padded length in tokens). Peak memory is therefore **set by the longest protein of a batch times the number of proteins in it, not by the region's size or the thread count**. Measured on the development Mac (32 GB, `funsuite-bgc-mac-map`, torch 2.13, 4 threads; one process per row, a synthetic random protein of the given length through the embedding loop that T112 measured, the same computation as one batch of upstream's `generate_embedding` (T132 replaced that loop by upstream's function: the law is about one batch, which did not change), resident set sampled every 50 ms; the loaded model itself is 5.3 GB resident, 5.5 GB at its peak while loading), the extra working set of one batch of `B` proteins padded to `T = residues + 2` tokens:

| batch (proteins x residues) | extra peak memory | time | law below |
| --- | --- | --- | --- |
| 1 x 500 / 1000 / 2000 / 3000 / 4000 | 0.07 / 0.22 / 0.67 / 1.76 / 2.99 GB | 2.7 / 5.2 / 12 / 22 / 34 s | 0.1 / 0.3 / 0.9 / 1.9 / 3.5 GB |
| 8 x 1000 | 2.13 GB | 41 s | 2.5 GB |
| 4 x 2000 / 8 x 2000 | 3.44 / 7.24 GB | 50 / 98 s | 4.0 / 7.9 GB |
| 32 x 300 / 32 x 600 | 1.16 / 4.20 GB | 41 / 90 s | 1.7 / 4.4 GB |
| 4 x 3000 | 7.47 GB | 86 s | 8.2 GB |
| 3 x 3839 | 8.75 GB | 91 s | 9.7 GB |

The working set fits `190 * B * T^2 + 115000 * B * T` bytes (`esm_batch_bytes`, the measured points rounded up ~10 %: it is never below a measured peak and at most 25 % above the peaks of 2 GB and more). What that means for real regions (the 30 antiSMASH regions of GCA_014839625.1, their proteins as upstream's parser gives them): 15 of the 30 regions hold a protein of more than 1020 aa, and in 11 the padded batch of upstream's consecutive 32 needs more than 8 GB: the largest, `WIWV01000053.1.region001`, has a 3839-aa CDS without domains among 15 proteins, so upstream pads all 15 to 3841 tokens, an estimated **49 GB** (the 38 to 50 GB peak and the swapping T85 saw on the 30-BGC sample match this region); six more need 14 to 20 GB (`WIWV01000001.1`: 27 proteins padded to 1689 tokens, 19.9 GB; `WIWV01000064.1`: 42 proteins, 19.2 GB; `WIWV01000005.1.region002`, `WIWV01000006.1`, `WIWV01000092.1`, `WIWV01000104.1`) and four 8.3 to 8.6 GB, each on top of the model's 5.3 GB. The estimate was checked against whole-process peaks: the four 8.3 to 8.6 GB regions, run with upstream's batch, peaked at 14.4 to 14.8 GB resident (5.3 GB model, 1.3 GB BGC-MAP ensemble, the batch).

*The bound.* The **ESM-2 working-set limit of the run is 8000 MB by default** (`FUNSUITE_BGC_MAC_MAP_ESM_MB`, in MB, read by the driver process; a value that is not a positive whole number stops the batch naming the variable). `generate_embedding` fixes `batch_size=32`, has no batching hook, reloads the model on every call and, given several BGCs, flattens their proteins into one list, so its batches **span BGC boundaries**: one call over a whole sample would pad 31 proteins to the longest protein of the sample (an estimated 100+ GB for GCA_014839625.1, which holds a 3839-aa protein), the failure T112 removed. The runner therefore plans the calls (`plan_esm_calls`) and gives upstream's function only frames whose every batch fits, one frame row per protein so that the plan sets the order: (1) when upstream's own batches over the sample's proteins, in the sample's order, all fit, **one call** holds them all (`esm_batching: "upstream"`, what upstream does with a frame of many BGCs); (2) otherwise the sample's proteins are sorted by length, longest first (ties keep their order), and cut into calls (`esm_batching: "length-sorted"`): a call starts at the longest protein left, `T` tokens; if a full batch of 32 padded to `T` fits, every later protein, being no longer, fits a batch of its own padded length, so that call takes **everything that remains**; if not, the call takes exactly the proteins that fit together at `T` (one batch) and the next call starts after them. Each call reloads the model from its 2.6 GB checkpoint (about 2 s each in the run below, with the file in the page cache), so only a sample with long proteins needs more than one call, and every region's vectors are put back in its enzyme-list order. A region's `esm_batches` is the number of batches that held its proteins (batches are shared between regions). With the limit, no batch needs more than about 8 GB above the model, so the process peaks at about 15 to 16 GB whatever the sample (the loaded model's 5.3 GB, the ensembles, the batch, and memory the allocator keeps between calls), and `chemical_classification.mem_mb` (16000) and `chemical_structure.mem_mb` (17000) declare the peaks T112 measured (`config/config.yaml`, `config/README.md`). **Re-measured with upstream's function (T132, driver run directly, 4 threads, a watchdog summing the resident memory of the whole process tree and killing above 20 GB):** the six antiSMASH regions of the demo sample NC_007199.1 (11, 26, 21, 41, 41 and 31 proteins, the longest 2159 aa) and BGC-MAP on four of them: upstream's batches over the sample do not fit (a 2161-token protein among 32), so the plan sorted the 171 proteins into **three calls** of 7 (one batch padded to 2161 tokens, estimated 7.95 GB), 27 (973 aa) and 137 (five batches, the longest protein 528 aa), 7 batches in all; the driver took **420 s and peaked at 11.15 GB**; the previous path (one region at a time, the model resident), run on the same copy and jobs under the same watchdog, took 709 s and peaked at 15.53 GB. With `FUNSUITE_BGC_MAC_MAP_ESM_MB=3000` the same jobs went through **six calls** (2, 6, 10, 17, 26 and 110 proteins, the longest 2159, 1239, 969, 704, 526 and 428 aa), 370 s, peak 10.10 GB: a lower limit costs a few model reloads and never the numbers (162 of 171 vectors bitwise identical to the previous path, the rest within 9.5e-7 absolute and 3.4e-7 relative L2, the four-decimal results identical). The measurements of T112 below were made with the previous loop and stay as the record of the law and of the regions of GCA_014839625.1; the T132 plan gives the same per-batch bound. **Any other protein is embedded whole, as upstream does: the bound never truncates.** A protein that does not fit the limit even alone (about 6.2k aa at 8000 MB, from `190 * T^2 + 115000 * T > 8 GB`; a single 12,000-aa protein needs about 29 GB) is refused *before* ESM-2 runs: the region's BGC-MAC and BGC-MAP values are `null` (`not_computed`) and the warning (`metadata.bgc_mac_warnings`, `metadata.bgc_map_warnings`) names the protein (its locus tag, protein id or gene), its length in aa, the memory it needs and the variable that raises the limit; the other regions of the sample are scored. Nothing is truncated or approximated instead. On CUDA, upstream's truncation to 1022 tokens bounds the batch, so none of this applies there (one call, `esm_batching: "upstream"`).

*Why sorting is allowed (equivalence, measured).* The attention mask ignores padding, so a protein's layer-33 first-token vector can differ with the batch only by float rounding. Measured on the real model with the driver's own code path: the same region embedded with upstream's batch, with the repacked plan, with one protein per batch (no padding at all) and at 4 and 10 threads gives **bitwise identical vectors** whenever the padded length is the same (the repacked plan of four regions of 14 to 22 proteins: 0.0 difference in every protein; the fixture region at 4 and 10 threads, one per batch and repacked: 0.0 in all 8 proteins), and otherwise differences of at most **1.9e-6 absolute** on vector elements of magnitude up to 9.5 (**at most 3.7e-7 relative L2 norm** per protein): the 1317-aa protein padded to 3841 tokens against alone, 6.0e-7; the same batch at 4 against 10 threads, 6.0e-7, so batching moves the vectors no more than the thread count does. Through upstream's predictors (`predict_MAC`, `predict_MAP`) that is at most 1.2e-7 on a BGC-MAC probability and 3e-8 on a BGC-MAP score, and **the four-decimal results were identical** in all 12 regions compared (BGC-MAC probabilities of the six classes; BGC-MAP scores of three SMILES). **T132 (upstream's function itself):** the six regions of NC_007199.1 embedded by the previous per-region path (the mirrored loop, the commit before T132, run on a copy of the demo sample) and by `generate_embedding` in the three calls above give **166 of 171 first-token vectors bitwise identical** and the other five (all in `region002`, proteins that the two paths padded to different lengths) within **9.5e-7 absolute, 2.6e-7 relative L2**, inside the T112 tolerance; the **four-decimal results are identical**: the BGC-MAC probabilities of the six classes for the 6 regions, and the BGC-MAP scores of the three SMILES that are scored (0.3453, 0.4837, 0.3882; the fourth is a fragment with a wildcard atom that T113 withholds), and they equal the numbers of the demo run's `chemical_classification.json` and `chemical_structure.json` made before T112. The 11 regions the default limit repacked in T112 were compared against the no-padding reference: repacked against one-protein-per-batch, as upstream's own batch cannot run for most of them on a 32 GB host. The base commit's embeddings of the fixture region and of `WIWV01000053.1.region002` are bitwise identical to this code's upstream-batch path. The tests pin the plan and the calls (`tests/test_bgc_mac_map.py`: a stand-in for `generate_embedding` that flattens and batches as upstream does and fails any batch above the limit) and, inside `funsuite-bgc-mac-map`, the vectors against upstream's own function on its own frame (`-m integration`). A side observation: on this CPU a padded batch is slower, not faster: one protein per batch took 35 to 72 s against 111 to 161 s for upstream's or the repacked batches on the same regions (4 threads); FunSuite keeps upstream's batches where they fit and does not optimise beyond the bound.

*Hardware dependence (upstream, unchanged).* `generate_embedding` truncates every protein to 1022 tokens (`toks[:, :1022]`, 1020 residues) only when `torch.cuda.is_available()`, and otherwise embeds it whole. **The same region can therefore score differently on a CUDA host and on a CPU (or MPS) host**: any region with a protein of more than 1020 residues (15 of the 30 regions above) sees a different input. FunSuite reproduces both branches as upstream has them and does not choose: `esm_truncated_to_1022` in every BGC-MAC / BGC-MAP result says which ran, and scores of different hosts must not be compared without it. How much it matters was measured on the CPU by cutting ESM-2's input to 1022 tokens exactly as `generate_embedding` does on CUDA (no CUDA host was available, so a real CUDA run is unverified): on three regions with one protein above 1020 aa each (`WIWV01000053.1.region002`, `WIWV01000008.1`, `WIWV01000036.1`) the BGC-MAC probability of a class moved by up to 0.0026, 0.029 and 0.043 (the top class, Terpene, was the same in all three) and the BGC-MAP score of the alpha-pinene SMILES by 0.0008, 0.0004 and 0.005. Regions whose proteins are all shorter than 1020 aa are identical on both.

### 2.7 CHAMOIS ChemOnt classes from the genes (`chamois`, T51; opt-in, T101)
**CHAMOIS** (*Chemical Hierarchy Approximation for secondary Metabolism clusters Obtained In Silico*; Larralde & Zeller, *bioRxiv* 2025, [DOI: 10.1101/2025.03.13.642868](https://doi.org/10.1101/2025.03.13.642868); source https://github.com/zellerlab/CHAMOIS, tag `v0.2.2` = commit `aabd6250`; GPL-3.0-or-later) predicts the probability of each of 539 ChemOnt classes from the Pfam domains of a BGC's genes, with a model trained on MIBiG 3.1. FunSuite runs the upstream command-line tool and converts its output; it never imports `chamois` (`src/funsuite_bgc_np/chamois.py` only launches it).

**CHAMOIS is optional and opt-in (decision 15, T101).** It runs locally and sends nothing anywhere, but it is a separate producer that a run may not need (and one more environment to install), so nothing runs unless it is asked for on each execution path: `funsuite chemical-classification --chamois`; `chemical_classification.chamois.enabled: true` in `config/config.yaml` (default `false`, in the integration config too; the Snakemake rule then passes `--chamois` and the `onstart` gate adds `chamois` to Chemical Classification's checks, otherwise it does neither); the web launcher's *Predict ChemOnt classes from the BGC sequence with CHAMOIS* box (unticked by default, with a readiness line from `GET /api/tools/availability`; a JSON boolean `chamois` in the start request). `funsuite chamois` (§4) is its own explicit command and is unchanged. `funsuite setup` still installs and checks the environment either way (`SetupStep("chamois")`, `--tools chamois`, `--tools classify`): opt-in governs running, never installing. `--skip-chamois` was removed; the old flag exits 2 and names `--chamois`.

**Where it runs.** CHAMOIS 0.2.2 is bioconda's noarch `chamois` package in conda env `funsuite-chamois` (`workflow/envs/chamois.yaml`, a helper environment without the funsuite package). The package carries the trained model (`chamois/predictor/predictor.json`) and the Pfam 38.0 profile HMMs of its features (`chamois/domains/Pfam38.0.hmm.zst`), so `funsuite setup --tools chamois` only creates the environment and stores `FUNSUITE_CHAMOIS_ENV`; nothing is downloaded at setup or run time. `funsuite chemical-classification` (and the Snakemake rule, whose `bgc_mac_map.yaml` environment inherits the variable from the shell that launched Snakemake) runs `chamois` from that environment's `bin/` and reads its output with that environment's interpreter.

**What runs.** For every BGC with an antiSMASH region (one antiSMASH did not predict is skipped, T631: *Skipped* below) Chemical Classification locates the regional GenBank file (the one BGC-MAC reads; **Region lookup** below); the file must hold one record whose every CDS carries a `/translation`. A file located for several BGCs (an antiSMASH region and a FunBGCeX BGC inside it) is read, staged and predicted once (problem 37 of the 2026-09-29 review: it used to be staged once per BGC, about 1 s each), under the key of the first BGC that reads it, and its prediction is given, as a copy, to each of them; the run's `records_submitted` / `records_predicted` count these distinct records, so they are fewer than `chamois_classified` (BGCs that received a prediction) when regions are shared. The records are written into `chemical_classification/chamois/chamois_input.gbk`, each renamed to a unique key (`bgc00001`, ...): CHAMOIS indexes its rows by record name, and antiSMASH gives every region of a contig the contig's LOCUS name. Then, once per sample:

```
<funsuite-chamois>/bin/chamois --no-color predict --cds --input chamois_input.gbk --output chamois_predictions.hdf5
<funsuite-chamois>/bin/python -I -c <read the AnnData file with anndata> chamois_predictions.hdf5 chamois_predictions.json
```

`--cds` makes CHAMOIS take the CDS `/translation`s as the genes; its default, Pyrodigal in metagenomic mode, is a prokaryotic gene finder that knows no introns, wrong for fungal regions. The HDF5 file (upstream's AnnData output: 539 probabilities per record, `obs` with `genes`, `length` and `ic`, `uns["chamois"]` with the version and the model's sha256) is kept.

**What the record holds.** `chamois` is a `ChamoisPrediction`: `method` (`upstream:chamois@0.2.2`), `genbank_file`, `record_name`, `genes`, `information_content` (upstream's `ic`), `probability_threshold` (0.5) and `classes`, every class whose probability is above 0.5, the call upstream makes itself (`predict` computes `ic` over `probas > 0.5`, `render` draws those classes), as `{chemont_id, name, probability}` in the model's order. The class tree upstream's `chamois render` draws is these classes and their ChemOnt parents. ClassyFire's fields stay ClassyFire's: a BGC can carry both, from different inputs (the genes, the predicted SMILES).

**When it is `null`, and how the report says why.** Two different things, never conflated:
- *Not requested* (the default): no CHAMOIS run happened. The report's `metadata.chamois_skipped` is `true` and `metadata.chamois_reason` reads "not requested (opt-in: --chamois / chemical_classification.chamois.enabled: true / the web launcher's CHAMOIS box): no CHAMOIS run happened"; `metadata.chamois` is `null`, `metadata.chamois_warnings` is empty and every record's `metadata.chamois_requested` is `false`. Nothing was missing, so no view or count treats it as missing data (the web shows "CHAMOIS was not requested for this sample"). A report written before T101 has no `chamois_requested`, so a `null` block cannot say whether CHAMOIS was requested, and the web says so.
- *Skipped: antiSMASH predicted no BGC there* (T631, board decision 73, the user's rule of 2026-11-01: "When no antismash BGC is predicted, CHAMOIS must be skipped"): CHAMOIS reads antiSMASH's region GenBank, so a BGC no antiSMASH region covers (it has no antiSMASH evidence and no region file of its scaffold overlaps its span: `chemical_structure.antismash_region_search`, `antismash_predicted_nothing`; a BGC only f-BGM, FunBGCeX or CoreFinder called, with or without the slice consolidation cut for it) is not an item CHAMOIS is asked about. It is not run for it, makes no `chamois_warnings` entry and no process, its record's `metadata.chamois_requested` is `true` and `metadata.chamois_error` is `skipped (no antiSMASH region: antiSMASH predicted no BGC here)`, and the step status counts only the BGCs with a region (CHAMOIS is `no_items` when none has one, `answered` or `degraded` over the others). When no BGC of the sample has an antiSMASH region CHAMOIS is not started at all (not even its health check): `metadata.chamois_skipped` is `true` and `metadata.chamois_reason` reads `skipped (no antiSMASH region: ...)`, not "not requested". Not a skip, because the search cannot prove antiSMASH predicted nothing: a BGC whose own antiSMASH evidence names a region the tree has no file of, an unreadable region file, a BGC with no consolidated record; each stays a miss with its reason (below). The same code runs for the CLI, the web job (its CHAMOIS card says `Skipped: ...`) and Snakemake. **BGC-MAC follows the same rule (T634, board decision 74, the user's answer of 2026-11-01):** BGC-MAC (opt-in; it reads the same region files) is skipped, not failed, for a BGC antiSMASH did not predict, by the same per-BGC flag (`ChemicalClassifier._without_antismash_region`): not run for it, no `bgc_mac_warnings` entry, `metadata.bgc_mac_error` is the same `skipped (no antiSMASH region: antiSMASH predicted no BGC here)` (`BGC_MAC_NO_ANTISMASH_REGION_REASON`), the step status counts only the BGCs with a region (BGC-MAC is `no_items` when none has one), and when no BGC of the sample has an antiSMASH region BGC-MAC is not started (no driver process; `metadata.bgc_mac_skipped` `true`, `metadata.bgc_mac_reason` the `skipped (no antiSMASH region: ... in this sample)` text, `metadata.bgc_mac` still `requested`); `metadata.bgc_mac_no_antismash_region` counts the BGCs (the CLI line says `(N BGC-MAC skipped: antiSMASH predicted no BGC there)`). A run on the real Starship sequence SSB000756.1 (one BGC, called by f-BGM and CoreFinder only) with `--bgc-mac` ended `failed` before and ends `complete`. The web runs no BGC-MAC and draws none of this.
- *Requested, no prediction for this BGC*: no regional GenBank file located (the warning says why), a file with other than one record, a CDS without `/translation`, CHAMOIS not installed (the CLI and Snakemake pre-flights stop before this, but a host that became not ready is recorded, never skipped silently), a failed run, or an output without the record. Each is one `{stage: "chamois", bgc_id, message}` entry of `metadata.chamois_warnings`, logged at WARNING level, and the same message is written into that BGC's record as `metadata.chamois_error` (a run-wide message, such as a failed run, into every record without its own); `metadata.chamois_requested` is `true`. The web shows it as an alert on that BGC's Chemical Classification tab.

**Web runner.** A web job runs CHAMOIS only when the launcher's box was ticked (`chamois: true` in `POST /api/pipeline/start`, a JSON boolean; anything else is a 400). Chemical Classification runs in-process in the `funsuite view` server, which reaches the upstream `chamois` command through `FUNSUITE_CHAMOIS_ENV` (the variable must be set in the server's environment, as for ADMET-AI) and reads the sample's own antiSMASH region files, so a job without antiSMASH regions gives every BGC a "no region GenBank file" reason. The job verifies CHAMOIS before BGC Mining starts (not after hours of mining) and again with Chemical Classification's tools, and its `chamois` card in Chemical Classification reads `bypassed` "Not requested" when unticked, `completed` with "N BGC(s) predicted from K region file(s) by CHAMOIS 0.2.2" (plus the misses) or `failed` with the reason when a requested run predicted no BGC; a failed CHAMOIS card does not stop the rest of the job, which keeps the REST classes. The launcher's readiness line comes from `GET /api/tools/availability` (`chamois.ready`, `check_tool_health("chamois")`: local checks only). In the results, a cluster's Chemical Classification tab shows the CHAMOIS card apart from ClassyFire's tree when CHAMOIS answered: the classes above 0.5 with their probabilities, information content and provenance. When it did not, the tab draws no card (T429, below): a run that did not ask for CHAMOIS gets one plain line ("Not requested (opt-in): CHAMOIS", with how to ask for it), and a requested run that gave this BGC nothing is listed with its recorded reason.

### What the web shows when a tool gave a result nothing (T429, decision 52)

The user's rule (2026-10-22): *when a tool such as ClassyFire is not able to run, this information must be shown in the web interface; do not show empty frontend components.* In the Chemical Classification views a result is drawn only for a tool that answered, and every other state is said with the tool's name, a **state word** and the reason this step recorded, in the record's own words (nothing inferred, no default value). `web/src/utils/toolStates.ts` is the one place the states are read, from the keys documented above through the one reader of every `<tool>_error` (`serviceReasons.ts`):

| State word | What the record holds |
| :--- | :--- |
| Answered | the tool's value (a ClassyFire or NP-Classifier label, a CHAMOIS block, the MIBiG class) |
| Failed | `metadata.<tool>_error` with the tool's own message (`HTTP 500 from ClassyFire ...`, upstream's exception text), with `<tool>_http_status` when it has one |
| Skipped | `metadata.<tool>_error` that starts `skipped (` (the producer's wording: `--skip-classyfire`, `--skip-npclassifier`) |
| Not asked | `metadata.withheld[<tool>]`: a partial structure, or a route that predicts no structure (the route's reason, verbatim) |
| No input | `no predicted SMILES`, or `metadata.mibig_chemical_class_reason` (no MIBiG hit) |
| No answer | the tool should have answered and the record holds neither an answer nor a reason (also a report written before the reason was recorded): the view says *The record gives no reason.* |
| Not run | the step wrote no record for the cluster |
| Not computed | `scaffold_family` (no tool produces it) |
| Not requested | an opt-in tool (CHAMOIS) the run did not ask for: one plain line, never a card or a row |

The **Chemical Classification page** (`#/chemical-classification`) says each tool's state once for the whole sample (`ToolStatesPanel`): a tool whose service was down for every cluster is one row with its reason and the clusters it concerns, not a repeat in every table row; the reasons of the states that are not a problem (*Not asked*) are folded under one disclosure. A cell of the table whose tool gave nothing prints only the state word and points at that row (`aria-describedby`); with no record at all the page says the step has no results for the sample and draws no table. The **cluster tab** draws the tree for the services that answered, the CHAMOIS block and the MIBiG class only when they hold a value, and lists every other tool once, in one box, with its state and reason (failures first). Both are checked by `web/src/tests/resultStates.test.mjs`, which renders the real components with the real records of five situations (ClassyFire answering; its server answering HTTP 500; every tool skipped; and three real datasets written by runs that ran BGC-MAC, which must show nothing of it: decision 55), and by a scan in `frontendGuidelines.test.mjs` that fails a result component drawn with no data and no state note.

**Region lookup (T102).** BGC-MAC and CHAMOIS read the same file for a BGC, located once per sample by the BGC's coordinates with Chemical Structure's locator (`antismash_region_lookup` in `chemical_structure.py`, the one RAIChU, the RiPP hunter and BGC-MAP use):

1. The slice consolidation cut for the BGC, `consolidated/clusters/<bgc_id>.gbk` (written when CoreFinder runs inside the consolidation, `--run-corefinder`), when the file itself says it is that BGC's region (T108): its DEFINITION reads `Consolidated BGC <id> on <scaffold>:<start>-<end> (...)` and the id, scaffold and 1-based span must equal the BGC's record. Ids are renumbered on every consolidation, so a file of the same name from an earlier run can describe another locus; such a file, one written by another tool or version (no such DEFINITION) and any file matched only by a name that holds the id are refused, never used, and the reason is appended to the reason of a BGC left without a region (`consolidated/clusters/BGC_016_NC_007199.1.gbk is not this BGC's region: its DEFINITION says BGC_016_NC_007199.1 on NC_007199.1:12000-80000, this BGC is ...`). A slice cannot be checked without the BGC's record, so it is not used then either. Nothing writes `<sample>/clusters/` and it is not read. A BGC that no antiSMASH region overlaps (f-BGM, FunBGCeX, icsBGC or CASSIS candidates) gets its own slice when `--run-corefinder` made one.
2. The BGC's consolidated record gives its scaffold, span and tool evidence: for a Chemical Structure report (which names BGCs only by id) it is the entry of the sample's BGC Mining report `consolidated/fungi_bgc_consolidated.json`; a consolidated report given as input (with or without structures) carries its own. The candidates are antiSMASH's region files of that scaffold, `antismash/<scaffold>.regionNNN.gbk` (the record id must equal the scaffold: `scaffold_1` never takes `scaffold_10.region001.gbk`; a scaffold named without its version, as FunBGCeX writes `NC_007199`, takes the files of `NC_007199.1`). The region the BGC's antiSMASH evidence names (`original_id` `regionNNN`) is used when its span overlaps the BGC; otherwise the region of the scaffold that overlaps the BGC the most. A region's span is read from its `##antiSMASH-Data##` structured comment: antiSMASH writes the region's Biopython location (`antismash/common/secmet/features/region/helpers.py:_build_annotations`), so the 1-based span is `Orig. start + 1` .. `Orig. end` (a real region of GCA_014839625.1 says `Orig. start :: 205244` for a region that starts at base 205245).
3. A BGC without a consolidated record (no BGC Mining report, no entry for its id, or an entry that is not a valid `ConsolidatedBGC`) only gets the one file of `antismash/` whose name holds its id (steps 1 and 2 need the record).

The first file of a scaffold-wide glob is never taken: it handed every BGC of a scaffold with several antiSMASH regions the scaffold's first region, and T51's interim fix (no file when the glob matched several) left 6 of 30 BGCs of GCA_014839625.1 and all 16 of NC_007199.1 without BGC-MAC and CHAMOIS values. A BGC outside every region of its scaffold (e.g. a FunBGCeX BGC between two regions) gets no file. Every miss is one warning of BGC-MAC and of CHAMOIS naming the reason: no consolidated record (and why), no antiSMASH region file of the scaffold, or no region overlapping the BGC's span, listing every candidate's span and the BGC's antiSMASH evidence or its absence. The file used is each record's `metadata.region_genbank_file` (relative to the sample directory; `null` when none was located; absent when BGC-MAC and CHAMOIS were both skipped). A FunBGCeX BGC inside an antiSMASH region is classified from that whole region, as Chemical Structure does for RAIChU and BGC-MAP.

**Watch (verified 2026-09-30).** PyPI has CHAMOIS 0.3.0 and 0.3.1 (2026-09-28), which add a pre-trained NP.classifier model and a `--labels` flag to select it (upstream `CHANGELOG.md`); bioconda still stops at 0.2.2 (`conda search -c bioconda chamois` lists 0.1.3 to 0.2.2), the release `workflow/envs/chamois.yaml` pins and the parser was verified with. An upgrade waits until bioconda ships 0.3.x; nothing is pip-installed at setup or run time.

**Measured (2026-09-28, osx-arm64).** 31 real fungal antiSMASH regions (422 CDS) in 0.98 s and 354 MB RSS; `funsuite chemical-classification` on GCA_014839625.1 in 1.8 s end to end with the other producers skipped, 342 MB RSS, for the 24 BGCs that had a region then; with the coordinate lookup (T102, 2026-09-29) all 30 in 2.0 s, 361 MB. The fixture region `tests/fixtures/bgc_mac/KV441386.1.region001.gbk` gives bit-identical probabilities staged with another region and alone.

---

## 3. Deliverables & Output Schema

On every execution, Chemical Classification exports two primary deliverables directly into `<sample_dir>/chemical_classification/`:

### 3.1 JSON Database: `chemical_classification.json`
Top-level container conforming to `ChemicalClassificationReport`:
```json
{
  "sample_id": "GCA_014839625.1",
  "created_at": "2026-09-16T12:04:12.313000+00:00",
  "total_classified_bgcs": 121,
  "classifications": [
    {
      "bgc_id": "BGC_013_WIWV01000006.1",
      "predicted_structure_smiles": "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C",
      "structure_route": "A_ASSEMBLE",
      "structure_source": "assembled",
      "structure_route_reason": {
        "code": "integrity_not_assessed",
        "gate": "G2",
        "core": null,
        "message": "catalytic integrity of the NRPS domains is not assessed (antiSMASH's active-site finder covers PKS, thioesterase and p450 only)"
      },
      "classyfire_kingdom": null,
      "classyfire_superclass": null,
      "classyfire_class": null,
      "classyfire_subclass": null,
      "npclassifier_pathway": "Amino acids and Peptides",
      "npclassifier_superclass": "Oligopeptides",
      "npclassifier_class": "Cyclic peptides; Dipeptides",
      "mibig_chemical_class": null,
      "funsuite_rule_based_class": "NRP",
      "scaffold_family": null,
      "confidence": null,
      "bgc_mac_prediction": "NRP",
      "bgc_mac_probabilities": {
        "NRP": 0.9657,
        "Other": 0.0124,
        "Polyketide": 0.0089,
        "RiPP": 0.0012,
        "Saccharide": 0.0008,
        "Terpene": 0.0110
      },
      "bgc_mac_top_probability": 0.9657,
      "bgc_mac_role": "secondary_opinion",
      "bgc_mac_correctness_note": "BGC-MAC is a secondary opinion and never sets a class. Measured on the 21 characterised ...",
      "method": "funsuite-heuristic:class-rule",
      "metadata": {
        "source": "ChemicalClassifier",
        "consensus_class": "NRPS",
        "monomer_count": 2,
        "monomers": ["Phe", "Val"],
        "mibig_chemical_class_reason": "no MIBiG hit",
        "region_genbank_file": "antismash/WIWV01000006.1.region001.gbk",
        "provenance": {
          "classyfire": "not_computed",
          "npclassifier": "upstream:npclassifier@78e52f1d2748-zenodo-5068687",
          "scaffold_family": "not_computed",
          "funsuite_rule_based_class": "funsuite-heuristic:class-rule",
          "bgc_mac": "upstream:bgc-mac@zenodo-20688675"
        },
        "predicted_structure_smiles": "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C",
        "is_cyclic": true,
        "raichu_details": {
          "source_mode": "antismash_region",
          "cyclisation_type": "condensative"
        },
        "npclassifier": {
          "smiles": "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C",
          "pathway_results": ["Amino acids and Peptides"],
          "superclass_results": ["Oligopeptides"],
          "class_results": ["Cyclic peptides", "Dipeptides"],
          "isglycoside": false,
          "upstream_commit": "78e52f1d27484841b303417dc2847430036092d6",
          "model_record": "zenodo-5068687",
          "models": ["NP_classifier_class_V1.hdf5", "NP_classifier_pathway_V1.hdf5", "NP_classifier_superclass_V1.hdf5"],
          "tensorflow": "2.10.0",
          "method": "upstream:npclassifier@78e52f1d2748-zenodo-5068687"
        }
      }
    }
  ],
  "classification_tsv_path": ".../chemical_classification/chemical_classification.tsv",
  "metadata": {
    "source_file": ".../chemical_structure/chemical_structure.json",
    "raichu_structures_classified": 12,
    "mibig_chemical_class_classified": 0,
    "mibig_chemical_class_warnings": [],
    "bgc_mac": "requested",
    "bgc_mac_reason": null,
    "bgc_mac_role": "secondary_opinion",
    "bgc_mac_correctness_note": "BGC-MAC is a secondary opinion and never sets a class. Measured on the 21 characterised ...",
    "bgc_mac_method": "upstream:bgc-mac@zenodo-20688675",
    "bgc_mac_classified": 121,
    "bgc_mac_skipped": false,
    "bgc_mac_warnings": [],
    "npclassifier_upstream_commit": "78e52f1d27484841b303417dc2847430036092d6",
    "npclassifier_model_record": "zenodo-5068687",
    "npclassifier_skipped": false,
    "npclassifier_unique_smiles": 11,
    "npclassifier_classified": 12,
    "npclassifier_driver_runs": 1,
    "npclassifier_warnings": [
      {"stage": "npclassifier", "smiles": "…", "message": "upstream NP-Classifier raised on this SMILES: ArgumentError: Python argument types in rdkit.Chem.rdmolops.AddHs(NoneType) did not match C++ signature: AddHs(RDKit::ROMol mol, bool explicitOnly=False, ...)"}
    ],
    "classyfire_mirror": "https://cfb.fiehnlab.ucdavis.edu",
    "classyfire_endpoint": "http://classyfire.wishartlab.com",
    "classyfire_submit_queries": true,
    "classyfire_skipped": false,
    "classyfire_unique_smiles": 11,
    "classyfire_classified": 3,
    "classyfire_stereo_free": 0,
    "classyfire_requests_sent": 9,
    "classyfire_queries_submitted": 0,
    "classyfire_cache_hits": 4,
    "classyfire_warnings": [
      {"stage": "classyfire", "smiles": "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C", "inchikey": "AJJOFNHJMBZAKN-JSGCOSHPSA-N", "message": "no ClassyFire entity for InChIKey AJJOFNHJMBZAKN-JSGCOSHPSA-N on https://cfb.fiehnlab.ucdavis.edu, http://classyfire.wishartlab.com; not submitted: query submission at http://classyfire.wishartlab.com is unavailable (ClassyFire gave no usable answer for query submission for … after 3 attempt(s): HTTP 500 from ClassyFire …)", "attempts": 0, "http_status": null}
    ]
  }
}
```

The `npclassifier_*` values in the example are illustrative (the cyclic dipeptide's real answer is upstream's for that SMILES: it is a function of the pinned code and models, identical to what the service answered on 2026-10-06). The ClassyFire outcome shown is the real one for that record's SMILES on 2026-09-23: neither host holds the cyclic dipeptide (origin `404`) and the origin refused the submission, so the four `classyfire_*` fields are `null`, `metadata.provenance.classyfire` is `not_computed`, and the reason sits in `metadata.classyfire_warnings`. A record ClassyFire does classify carries the label names in the four fields, `metadata.provenance.classyfire = "upstream:classyfire@2.1"` and, under `metadata.classyfire`, every level as `{name, chemont_id}` (see the aspirin example in §2.4). `classyfire_unique_smiles`, `classyfire_classified`, `classyfire_requests_sent`, `classyfire_queries_submitted` and `classyfire_cache_hits` mirror the NPClassifier counters. `npclassifier_unique_smiles` counts distinct SMILES sent (or that would have been sent), `npclassifier_classified` counts records that received an answer (two BGCs sharing a SMILES both count), and `npclassifier_requests_sent` + `npclassifier_cache_hits` show how many answers came from the network versus the on-disk cache.

### 3.2 Tabular Summary: `chemical_classification.tsv`
Standardized 23-column tab-delimited file (`structure_completeness`, column 18, was added by T113; `structure_route` and `structure_source`, by T230; `bgc_mac_top_probability` and `bgc_mac_role`, by T455; the last column, `classyfire_matched_on`, by T462: every earlier column keeps its place and name). Columns 3-6 hold the ChemOnt label names ClassyFire returned (their `chemont_id` is in the JSON record's `metadata.classyfire`) or `N/A`; columns 7-9 hold the `"; "`-joined NPClassifier answer or `N/A`; columns 12 and 13 are `N/A` in every row.
1. `bgc_id`
2. `predicted_structure_smiles`
3. `classyfire_kingdom` (ChemOnt Kingdom name, or `N/A`)
4. `classyfire_superclass` (idem)
5. `classyfire_class` (idem)
6. `classyfire_subclass` (idem)
7. `npclassifier_pathway` (`"; "`-joined upstream answer, or `N/A`)
8. `npclassifier_superclass` (idem)
9. `npclassifier_class` (idem)
10. `mibig_chemical_class` (the MIBiG hit's `cluster_type`, a biosynthetic class, or `N/A`)
11. `funsuite_rule_based_class`
12. `scaffold_family` (`N/A`)
13. `confidence` (`N/A`)
14. `bgc_mac_prediction` (BGC-MAC is opt-in: `N/A` for every BGC of a run that did not ask for it)
15. `bgc_mac_probabilities`
16. `chamois_classes` (the CHAMOIS classes, `"; "`-joined as `<chemont_id> <name> (<probability>)`; empty when it predicted none, `N/A` when it gave no value)
17. `method`
18. `structure_completeness` (`complete` or `partial` (T113: a SMILES with a wildcard atom; columns 3-9 are then `N/A` because neither service was asked, and the reason is in the JSON record's `metadata.withheld`), or `N/A` when there is no SMILES or it was not assessed)
19. `structure_route` (T230: the Chemical Structure record's locus route, `A_ASSEMBLE` ... `SKIP`, or `N/A` for a Chemical Structure report written before the route existed; where it is not `A_ASSEMBLE`, columns 2-9 are `N/A` because the route holds no structure, and the JSON record's `metadata.withheld` says so; columns 10-11 and 14-16 do not depend on it)
20. `structure_source` (T230: `assembled` or `none`, or `N/A` for a report written before T233)
21. `bgc_mac_top_probability` (T455: the probability of the class in `bgc_mac_prediction`, four decimals, or `N/A`)
22. `bgc_mac_role` (T455: `secondary_opinion` when BGC-MAC answered, else `N/A`)
23. `classyfire_matched_on` (T462: how ClassyFire's answer was matched, `exact_inchikey` or `stereo_free_inchikey` (columns 3-6 are then the class of the compound without stereochemistry), or `N/A` when ClassyFire gave no answer for the BGC or the record does not say)

---

## 4. Command-Line Execution Reference

**Pre-flight.** Only with `--bgc-mac` (opt-in, decision 55), `funsuite chemical-classification` verifies the BGC-MAC assets (`bgc_mac_map`: the upstream clone, whose `HEAD` must be the pinned commit `d611981` (T297: `funsuite setup` checks it out; a clone at another commit is not ready and is not moved at run time), `MAC_default.ckpt`, `MAP_default.ckpt`, `esm2_t33_650M_UR50D.pt` and its `-contact-regression.pt` at their published byte sizes, and the packages, probed in the interpreter of `FUNSUITE_BGC_MAC_MAP_ENV`) before any work and aborts with a `funsuite setup` instruction if anything is missing; nothing is downloaded at run time, and the runner md5-verifies each file again before loading it. Unless `--skip-npclassifier` is given, it also verifies NP-Classifier (`npclassifier`: the pinned clone, the three models and the `funsuite-npclassifier` environment; nothing downloaded and no model loaded, see §2.3), and unless `--skip-classyfire` is given, the ClassyFire settings (`classyfire`: `rdkit` importable, `http(s)` mirror / origin URLs, writable cache directory; no network access, see §2.4). Only with `--chamois` (opt-in, T101), it verifies CHAMOIS (`chamois`: the `chamois` binary in the `bin/` of `FUNSUITE_CHAMOIS_ENV`, and `chamois-tool`, `anndata`, `h5py`, `pyhmmer`, `gb-io` and the bundled model and HMMs probed in that environment's interpreter, §2.7); a run without it does not check the environment, and does not need it. The Snakemake `classify` pre-flight applies the same gate (`chemical_classification.chamois.enabled: true` adds `chamois` to it, the default `false` leaves it out), and verifies ClassyFire with the `classyfire:` section of the workflow config (its endpoint and `cache_dir`), not the package defaults (T119), and NP-Classifier like the other local tools (it reads no setting but `enabled`, T191); `chemical_classification.bgc_mac.enabled: true` adds `bgc_mac_map` to the gate the same way (opt-in, decision 55, T455: the default `false` leaves it out); the web runner verifies CHAMOIS, before BGC Mining starts and again before Chemical Classification, only when the launcher's box is ticked. **Logs (T119).** `funsuite.chemical_classification` writes each record once to the terminal and to the run's tool log (`process_sample(log_file=...)`); it does not propagate to the root logger (see the Bioactivity & Properties guide, *Logs*). BGC-MAC's packages are the `ml` and `bgcmac` extras of `pyproject.toml` (`bgcmac` = `rdkit`, `tensorboard`, `pytz`, `gradnorm-pytorch`, what the upstream `experiment/` package imports), which only `workflow/envs/bgc_mac_map.yaml` installs (T85); the NP-Classifier driver's packages (TensorFlow 2.10, RDKit 2021.03.5, Dash and the rest of what upstream's `app.py` imports) are only in `workflow/envs/npclassifier.yaml`, whose interpreter `FUNSUITE_NPCLASSIFIER_ENV` names (the running environment needs only `rdkit` for the wildcard rule), and the ClassyFire client needs `rdkit` for the InChIKeys, which the root `environment.yml` declares as a conda-forge package (decision 11; `workflow/envs/classyfire.yaml` is the minimal environment of the standalone `classyfire` adapter).

Chemical Classification is executed via the unified `funsuite` CLI entry point:

```bash
# Standard invocation on a sample results directory (NP-Classifier, ClassyFire and the offline labels; BGC-MAC and CHAMOIS are opt-in):
funsuite chemical-classification results/GCA_014839625.1

# The BGC-MAC driver run (when asked for) is bounded by --timeout-min (default 1440 min, `timeouts.chemical_classification` in
# config/config.yaml for Snakemake): past it its process group is killed and the command fails (T88).
funsuite chemical-classification results/GCA_014839625.1 --timeout-min 2880

# Every available CPU by default (T100): the BGC-MAC driver's torch/BLAS pools and CHAMOIS' --jobs
# (its HMMER search) and the NP-Classifier driver's TensorFlow pools run with --cpus threads; ClassyFire is a REST call. --cpus N caps
# it (the Snakemake rule passes its `threads`; the web job its CPU slider). More threads do not raise the
# memory peak, which follows the longest protein of an ESM-2 batch and is bounded by the driver to
# FUNSUITE_BGC_MAC_MAP_ESM_MB (default 8000 MB above the model): about 15 GB for 8 regions, one with a
# 3839-aa protein, at 4 threads (T112; config/README.md, "Threads"; raise or lower the variable for the host).
funsuite chemical-classification results/GCA_014839625.1 --cpus 4

# Ask for the BGC-MAC secondary opinion (opt-in since decision 55; its measured correctness is in the log and in --help; the web never runs it):
funsuite chemical-classification results/GCA_014839625.1 --bgc-mac
# --skip-bgc-mac is an accepted no-op (BGC-MAC is off unless asked for); with --bgc-mac it is a usage error.

# Install NP-Classifier once (phase 1 builds funsuite-npclassifier, 1.9 GB; phase 2 clones upstream at its
# pinned commit and downloads the 0.73 GB of Zenodo models; the only step that needs the network), then
# re-activate the root env so FUNSUITE_NPCLASSIFIER_ENV is set, and check it:
funsuite setup --tools npclassifier
conda deactivate && conda activate funsuite-bgc-np
funsuite setup --check-only        # the npclassifier row must read ready

# NP-Classifier runs locally (no network): run it without ClassyFire on an offline host, or not at all:
funsuite chemical-classification results/GCA_014839625.1 --skip-classyfire
funsuite chemical-classification results/GCA_014839625.1 --skip-npclassifier   # npclassifier_* stay null, provenance not_computed

# The REST options were removed in T191: --npclassifier-endpoint / -timeout / -retries / -rate / -cache-dir
# (and --endpoint ... --cache-dir of `funsuite npclassifier`) exit 2 naming `funsuite setup --tools
# npclassifier` and --timeout-min. The run is bounded by --timeout-min (timeouts.chemical_classification / timeouts.npclassifier).

# Standalone NPClassifier call for one SMILES (verification: aspirin -> pathway "Shikimates and Phenylpropanoids"),
# one driver process, no network:
funsuite npclassifier --smiles "CC(=O)Oc1ccccc1C(=O)O"

# Standalone NPClassifier over every unique SMILES of a report (Chemical Structure, BGC Mining with structures or Chemical Classification),
# or a text file with one SMILES per line; results and failures in one JSON:
funsuite npclassifier --input results/GCA_014839625.1/chemical_structure/chemical_structure.json \
    --output results/GCA_014839625.1/npclassifier/npclassifier_results.json

# Proof that it needs no network (macOS): the same command under a profile that denies every connection
sandbox-exec -p '(version 1)(allow default)(deny network*)' \
    funsuite npclassifier --smiles "CC(=O)Oc1ccccc1C(=O)O"

# Offline host: make no ClassyFire request (classyfire_* fields stay null, provenance not_computed):
funsuite chemical-classification results/GCA_014839625.1 --skip-classyfire

# ClassyFire settings (defaults: Fiehn HTTPS mirror first, Wishart origin second, query submission on a
# miss, 30 s timeout, 3 attempts, 1 request/s, 10 s poll interval, 600 s poll timeout, cache
# ~/.funsuite/classyfire/cache); e.g. lookup only (no submission), no mirror, and a shared cache:
funsuite chemical-classification results/GCA_014839625.1 \
    --classyfire-lookup-only --classyfire-mirror "" \
    --classyfire-timeout 60 --classyfire-retries 5 --classyfire-rate 4 \
    --classyfire-cache-dir /shared/funsuite/classyfire-cache

# Standalone ClassyFire call for one SMILES (verification: aspirin -> kingdom "Organic compounds"
# [CHEMONTID:0000000], direct parent "Acylsalicylic acids" [CHEMONTID:0004577], classification_version 2.1):
funsuite classyfire --smiles "CC(=O)Oc1ccccc1C(=O)O"

# Standalone ClassyFire over every unique SMILES of a report or a text file, lookup only:
funsuite classyfire --input results/GCA_014839625.1/chemical_structure/chemical_structure.json \
    --output results/GCA_014839625.1/classyfire/classyfire_results.json --lookup-only

# Standalone BGC-MAC prediction on any regional GenBank file (upstream code, batch driver in
# funsuite-bgc-mac-map through FUNSUITE_BGC_MAC_MAP_ENV):
funsuite bgc-mac results/GCA_014839625.1/antismash/WIWV01000021.1.region001.gbk

# Ground truth: upstream's unmodified experiment/predict_new.py as a subprocess, its MAC_*.csv parsed:
funsuite bgc-mac results/GCA_014839625.1/antismash/WIWV01000021.1.region001.gbk --upstream-cli --output mac_upstream.json

# CHAMOIS (T51, opt-in since T101): install its environment once (`funsuite setup` does it either way),
# then ask for it with --chamois; without the flag no CHAMOIS run happens and the report says
# "not requested". Alone besides the offline labels:
funsuite setup --tools chamois
funsuite chemical-classification results/GCA_014839625.1 --chamois
funsuite chemical-classification results/GCA_014839625.1 --chamois --skip-npclassifier --skip-classyfire
# --skip-chamois was removed (off is the default): it exits 2 and names --chamois.

# Standalone CHAMOIS on region GenBank files (every record one BGC; the staged input, the HDF5 output
# and its JSON export kept in --workdir; --jobs sets chamois --jobs, the threads of its HMMER search):
funsuite chamois results/GCA_014839625.1/antismash/*.region*.gbk --output chamois_results.json --workdir chamois_run --jobs 4

# Direct input from Chemical Structure JSON output:
funsuite chemical-classification results/GCA_014839625.1/chemical_structure/chemical_structure.json \
    --output results/GCA_014839625.1/chemical_classification/chemical_classification.json \
    --output-tsv results/GCA_014839625.1/chemical_classification/chemical_classification.tsv
```

**Input report and exit status (T136).** A sample directory is read from `chemical_structure/chemical_structure.json`, else `chemical_structure/fungi_bgc_consolidated_with_structures.json`, else `consolidated/fungi_bgc_consolidated.json`; a file path is read as given. What the command does with each input:

| Input | Exit | What is said |
| :--- | :--- | :--- |
| a sample directory with none of the three reports | 2 | `funsuite: error: No report in <dir>: looked for <the three files>. Run `funsuite chemical-structure <dir>` first ...`; no traceback, no run directory, nothing written |
| a file that is not JSON, JSON that is not an object, an object with neither a `predictions` nor a `bgcs` list, or a list whose entries are not objects | 2 | `funsuite: error: Cannot read <file> as a JSON report: ...` or `<file> is not a FunSuite report: expected ...; its keys are: ...` |
| a BGC Mining report and no `chemical_structure/chemical_structure.json` beside it | 0 | one `[WARNING] [Chemical Classification]` line (terminal and the tool log): the file read, the Chemical Structure report that is missing, `funsuite chemical-structure <dir>`, and how many BGCs carry a predicted structure: the NPClassifier and ClassyFire fields (they classify a structure) stay null for the rest; the MIBiG-hit class, the rule class and BGC-MAC do not need one |
| a report with 0 BGCs | 0 | `0 BGCs in <file>: nothing to classify (a genome with no BGC is a result, not an error: exit status 0)` instead of `Step 3 Complete`; the report is written with `total_classified_bgcs: 0` |
| a report with BGCs and no predicted structure | 0 | `Step 3 Complete: N BGC(s) processed.` and `0 of N BGC(s) have a predicted structure: NPClassifier and ClassyFire had nothing to classify` (only the services this run did not skip are named) |

Exit 2 is the usage-error status `funsuite chemical-structure` already uses for a missing input; it is raised before the pre-flight and any work. Exit 0 for a genome with no BGC is intended: the web app shows a zero-BGC dataset as a truthful state, and Snakemake and the web runner reach this case with the Chemical Structure report of a BGC Mining report with no BGC. `ChemicalClassifier.process_sample` raises `funsuite_bgc_np.step_reports.ReportInputError` (a `ValueError`) for the first two rows, before it writes anything.

**Snakemake.** The `chemical_classification` rule reads the `npclassifier:` section of `config/config.yaml` for one key, `enabled` (`false` passes `--skip-npclassifier`; the keys of the removed REST call stop the workflow when it is parsed, T191), runs in Snakemake's copy of `bgc_mac_map.yaml` and reaches NP-Classifier's own environment through the stored `FUNSUITE_NPCLASSIFIER_ENV`, and forwards the `classyfire:` section (`enabled`, `mirror`, `endpoint`, `submit_queries`, `timeout_s`, `max_retries`, `requests_per_second`, `poll_interval_s`, `poll_timeout_s`, `cache_dir`) as `--classyfire-*` flags (`submit_queries: false` → `--classyfire-lookup-only`) through `BgcMacClassificationStrategy`; `enabled: false` passes `--skip-classyfire`. CHAMOIS is opt-in: the `chemical_classification.chamois:` section with `enabled: true` passes `--chamois` (the default `enabled: false` passes nothing: no CHAMOIS run, no pre-flight of it). BGC-MAC is opt-in the same way (decision 55, T455): `chemical_classification.bgc_mac.enabled: true` passes `--bgc-mac` and adds `bgc_mac_map` to the `onstart` gate; the default `false` passes nothing. The strategy keeps its registered name `bgc_mac` (`chemical_classification.method`): it predates decision 55 and no longer means that BGC-MAC runs. The `npclassifier` and `classyfire` tool adapters (`workflow/scripts/adapters/npclassifier.py`, `classyfire.py`, registered in `ToolAdapterFactory`; `workflow/envs/classyfire.yaml` is the latter's minimal environment) wrap the standalone `funsuite npclassifier` / `funsuite classyfire --input … --output …` for any SMILES list (the NP-Classifier adapter takes `output_name` only and refuses the removed REST keys). The integration config (`.tests/integration/config/config.yaml`) sets both `enabled: false`: it installs neither NP-Classifier's environment and models nor reaches the network.

### Programmatic Python API
```python
from pathlib import Path
from funsuite_bgc_np.classyfire import ClassyFireClient, ClassyFireConfig
from funsuite_bgc_np.npclassifier import NPClassifierDriver
from funsuite_bgc_np.chemical_classification import ChemicalClassifier

classifier = ChemicalClassifier()
report = classifier.process_sample(
    input_path=Path("results/GCA_014839625.1"),
    # optional: a driver with its own thread count (default: the classifier's `cpus`) and a ClassyFire
    # client with non-default settings (default: the Fiehn mirror plus the Wishart origin, submission on)
    npclassifier_driver=NPClassifierDriver(threads=4),
    classyfire_client=ClassyFireClient(ClassyFireConfig(submit_queries=False)),
    # skip_npclassifier=True runs no NP-Classifier, skip_classyfire=True makes no request to ClassyFire
)

# A sample with no report (or an unreadable one) raises funsuite_bgc_np.step_reports.ReportInputError, a ValueError (T136).
print(f"Total classified BGCs: {report.total_classified_bgcs}")
print(f"NPClassifier: {report.metadata['npclassifier_classified']} classified, "
      f"{len(report.metadata['npclassifier_warnings'])} failed")
print(f"ClassyFire: {report.metadata['classyfire_classified']} classified, "
      f"{len(report.metadata['classyfire_warnings'])} unclassified/failed")

# One SMILES, directly:
results, failures = NPClassifierDriver().classify_many(["CC(=O)Oc1ccccc1C(=O)O"])   # one local driver process
answer = results["CC(=O)Oc1ccccc1C(=O)O"]
print(answer.pathway_results, answer.method)   # ('Shikimates and Phenylpropanoids',) upstream:npclassifier@78e52f1d2748-zenodo-5068687
chemont = ClassyFireClient().classify("CC(=O)Oc1ccccc1C(=O)O")
print(chemont.kingdom, chemont.direct_parent, chemont.method)
# ChemOntNode(name='Organic compounds', chemont_id='CHEMONTID:0000000') ChemOntNode(name='Acylsalicylic acids', chemont_id='CHEMONTID:0004577') upstream:classyfire@2.1
```


## Status level (T452)

Chemical Classification (`funsuite chemical-classification`) ends with one status level, `complete`, `degraded` or `failed`, written to its report as `step_status` and printed where the step ends
(`✓ ... complete`, `⚠ ... degraded — <tool> answered N of M BGCs (<recorded reason>)`, `✗ ... failed`; also appended to the run's
`<step id>/step_status.log`). The tools it counts: NP-Classifier and ClassyFire (each BGC with a whole predicted SMILES; a structure withheld on purpose or a record with no SMILES is not eligible), BGC-MAC and CHAMOIS (opt-in; each BGC). The MIBiG-hit class and the rule class read the report and cannot fail, so they are not counted. A tool the run did not ask for (an opt-in tool left off, `--skip-<tool>`) is `not_requested`
and never degrades the step; the counts and reasons come only from what the step already records, and a report written before the field has no status
(the web says "not recorded", never `complete`). The exit code is unchanged: a degraded step is not a failure. **ClassyFire answering none of the 4 SMILES of the Af293 run is now `degraded`**, with the recorded reasons (audit C19), while NP-Classifier answered; with ClassyFire the only asked tool it would be `failed`. ClassyFire is a REST service: every answer carries `metadata.classyfire.response` (`reproducible: false`, the host, the HTTP status, `response_sha256` of the response as received, its size, the `Server` header and the `classification_version` the service states), and the web labels the result non-reproducible. NP-Classifier is local (T191) and is not. The rule, the REST labels and the
fields are in `docs/pipeline_five_steps.md` §5.1 and `docs/data_dictionary.md` §13.

**A stereo-free ClassyFire answer counts as answered (T462, board decision 57).** When ClassyFire answers the entity of the structure without its stereochemistry (`metadata.classyfire.matched_on` `stereo_free_inchikey`, §2.4), the BGC has a ClassyFire class: it is counted as answered and does not degrade the step, its `RestResponse` (the hash of the answer as received) is kept as T452 made it, and the step says it: the ClassyFire entry of `step_status.tools` carries a `caveat` ("ClassyFire's class of the compound without stereochemistry (the service has no entry for this stereoisomer): N of M BGCs with a ClassyFire answer."), which the step's one-line summary appends and the web prints under the level. The caveat never changes the level; an exact answer and a report written before T462 have none.
