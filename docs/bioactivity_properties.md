# Step 5 — Bioactivity & Properties

## 1. Overview & Architecture

Bioactivity & Properties is the last pipeline step. It reads the Chemical Classification report (`chemical_classification/chemical_classification.json`; it falls back to `chemical_structure/chemical_structure.json` and then to `consolidated/fungi_bgc_consolidated.json`) and writes one `BioactivityProperties` record per BGC.

**What it computes.** Three upstream tools, each labelled per field in `metadata.provenance`; the third, Deep-PK, is **opt-in** (it sends the SMILES to an external server, so a run computes it only when asked):

1. **`molecular_weight`, PIKAChU.** For every BGC that carries a predicted SMILES (RAIChU, Chemical Structure) the SMILES is parsed with PIKAChU (Terlouw et al., *J. Cheminform.* 2022, DOI: [10.1186/s13321-022-00616-5](https://doi.org/10.1186/s13321-022-00616-5); `pikachu.general.read_smiles`, explicit hydrogens) and the average molecular mass is the sum of PIKAChU's `element_to_amu` table over the parsed atoms. PIKAChU 1.x has no dedicated mass function, so this summation is the only PIKAChU-derived descriptor. It is an average mass (not a monoisotopic one), labelled `upstream:pikachu-chem@<version>`. A SMILES PIKAChU cannot parse (or that yields no atoms) leaves `molecular_weight` `null` with the reason in `metadata.molecular_weight_error`.
2. **`logp`, `tpsa`, `hbd`, `hba`, `qed`, `lipinski_violations`, ADMET-AI (T40).** ADMET-AI (Swanson et al. 2024, *Bioinformatics* 40(7): btae416, DOI: [10.1093/bioinformatics/btae416](https://doi.org/10.1093/bioinformatics/btae416); source [swansonk14/admet_ai](https://github.com/swansonk14/admet_ai), PyPI `admet_ai` 2.0.1) is a set of Chemprop ensembles trained on the Therapeutics Data Commons ADMET datasets. Bioactivity & Properties writes the unique predicted SMILES of the sample to `bioactivity_properties/admet_ai/admet_ai_input.csv`, runs the upstream command `admet_predict --data_path admet_ai_input.csv --save_path admet_ai_predictions.csv --smiles_column smiles` once, and parses the CSV it writes (`src/funsuite_bgc_np/admet_ai.py`; the verified contract is in [§5](#5-verified-upstream-contract-admet_ai-201)). The RDKit physicochemical block of that row fills the six fields: `logp` = `logP` (Crippen), `tpsa`, `hba` / `hbd` (RDKit counts as integers), `qed`, and `lipinski_violations` = `4 - Lipinski` (ADMET-AI reports how many of the four rule-of-five conditions are *satisfied*). Everything else in the row is kept verbatim in `metadata.admet_ai`: ADMET-AI's own `molecular_weight` (RDKit `MolWt`), `stereo_centers`, the `PAINS_alert` / `BRENK_alert` / `NIH_alert` match counts (`physchem`), the 41 TDC ADMET endpoint predictions (`admet`: `AMES`, `BBB_Martins`, `hERG`, `Caco2_Wang`, `Clearance_Hepatocyte_AZ`, …) and their DrugBank-approved percentiles (`drugbank_percentiles`). Provenance is `upstream:admet-ai@2.0.1`. A SMILES RDKit rejects is dropped by ADMET-AI before prediction; its record keeps `null` in the six fields with the reason in `metadata.admet_ai_error`. Nothing is computed in FunSuite: no descriptor, filter catalogue or model is reimplemented.
3. **`deeppk`, the Deep-PK web service (T91; opt-in, T95).** Deep-PK (Myung, de Sá & Ascher, *Nucleic Acids Res.* 2024, 52(W1): W469-W475, DOI: [10.1093/nar/gkae254](https://doi.org/10.1093/nar/gkae254)) predicts 73 pharmacokinetic and toxicity endpoints (64 ADMET, 9 general properties) with graph neural networks and graph-based signatures. It is published only as a web service of the University of Queensland (<https://biosig.lab.uq.edu.au/deeppk/>, "This website is free for all users"; no code or weights), so `src/funsuite_bgc_np/deeppk.py` only calls it: the unique predicted SMILES of the sample go out as one job, which is polled until the answer, **each molecule once** (T119: spellings of one molecule, meaning the same RDKit canonical SMILES, are submitted as the first spelling seen, and the answer is given to every spelling: a BGC's `deeppk.submitted_smiles` names the spelling that was sent), and each record gets the service's own answer in its `deeppk` block (per endpoint: category, name, task, prediction, probability, interpretation; `method: upstream:deep-pk@<retrieval date>`, since the API exposes no version). **Deep-PK is off unless you ask for it** (decision 15, T95): `funsuite bioactivity-properties --deeppk`, `deeppk.enabled: true` in `config/config.yaml` or the web launcher's box. **Then the unique predicted SMILES are sent to that server** (University of Queensland), which deletes stored data 7 days after the results are ready (its privacy page, re-read on 2026-09-29); nothing is sent by default, on any of the three execution paths. Deep-PK and ADMET-AI overlap (BBB penetration, hERG, solubility, CYP inhibition, ...): both answers are kept, each with its own provenance, and Deep-PK never fills or overrides an ADMET-AI field. A molecule the service refuses or cannot process keeps `deeppk: null` with the service's reason in `metadata.deeppk_error`. **So does every molecule left without an answer when the service fails as a whole** (T433, decision 53): an unreachable service, a persistent HTTP error, a job past its deadline or an answer that does not follow the verified shape ([§6](#6-verified-upstream-contract-deep-pk-web-service)). The failure is recorded, not raised: each affected record carries the error's own message in `metadata.deeppk_error`, the report carries it once in `metadata.deeppk.error`, the answers already held (the cache, an earlier job of the run) are kept, a job after the failed one is not submitted, and the step **still writes its report and TSV with the PIKAChU and ADMET-AI values** and exits 0, as Chemical Classification does when ClassyFire cannot answer. Before T433 the step raised, wrote no report and the job failed, so the ADMET-AI and PIKAChU results were lost with it (found by T429 on a real web job). It is one code path (`BioactivityPropertiesPredictor.process_sample`, which asks `DeepPKClient.predict_many(..., record_service_errors=True)`), so the CLI, Snakemake's rule and the web runner behave alike; only `funsuite deeppk`, whose sole work is Deep-PK, still exits 1 when the service is unreachable. Without the opt-in every `deeppk` is `null` and the report says so (`metadata.deeppk` is `{"enabled": false, ..., "reason": "not requested ..."}`, each record's `metadata.deeppk_requested` is `false`): a run that never asked is not a run with missing data. `--skip-deeppk` was removed; it exits 2 and names `--deeppk`.

**What it does not compute.** `rotatable_bonds` (ADMET-AI has no such column and no other descriptor tool is wired), the five bioactivity propensity scores (`antibacterial_score`, `antifungal_score`, `cytotoxic_anticancer_score`, `antiviral_score`, `immunosuppressive_score`) and `predicted_targets` are `null` / empty and declared `not_computed` in `metadata.provenance`. Earlier releases filled these and the six ADMET-AI fields with hand-written approximations (an ad-hoc atom-count logP presented as Wildman-Crippen, an Ertl-like TPSA table, a QED-like penalty), monomer-table and per-class guesses (`MonomerFallback`, `ClassFallback`) and constant per-class bioactivity scores and target lists; none came from an upstream tool, so they were removed in T11.

**Record-level `method`.** `upstream:admet-ai@<version>` when ADMET-AI predicted the SMILES (the tool behind the drug-likeness profile), else `upstream:pikachu-chem@<version>` when only the molecular weight was computed, else `not_computed`. `metadata.provenance` states the source of every field. Deep-PK does not change it: its label is `deeppk.method` (and `metadata.provenance.deeppk`).

```
     Chemical Classification report (or Chemical Structure report / BGC Mining consolidated JSON)
                                   │
                                   ▼
         ┌──────────────────────────────────────────────────────────────┐
         │                BioactivityPropertiesPredictor                │
         │  • unique SMILES → admet_ai/admet_ai_input.csv               │
         │    admet_predict (upstream CLI, admet_ai 2.0.1) → preds CSV  │
         │    → logp / tpsa / hbd / hba / qed / lipinski_violations     │
         │      (method = upstream:admet-ai@2.0.1), raw row in          │
         │      metadata.admet_ai                                       │
         │  • PIKAChU: parse SMILES, sum element_to_amu →               │
         │    molecular_weight (upstream:pikachu-chem@<version>)        │
         │  • Deep-PK web service: one job over the unique SMILES       │
         │    (POST, then GET polls) → deeppk block per record          │
         │    (upstream:deep-pk@<retrieval date>), cache per SMILES     │
         │  • rotatable_bonds, bioactivity scores, targets: null,       │
         │    not_computed                                              │
         └─────────────────────────────┬────────────────────────────────┘
                                       │
                    ┌──────────────────┴──────────────────┐
                    ▼                                     ▼
         [bioactivity_properties.json]             [bioactivity_predictions.tsv]
         • one record per BGC                 • 19 columns, N/A where not computed
         • per-field provenance               [admet_ai/admet_ai_input.csv]
         • raw ADMET-AI row per SMILES        [admet_ai/admet_ai_predictions.csv]
         • Deep-PK block per SMILES
```

**Environment.** ADMET-AI's stack (torch ≥ 2.8, chemprop ≥ 2.2.2, lightning, rdkit ≥ 2025.9.5) never enters the root `environment.yml`: it lives only in `workflow/envs/admet_ai.yaml` (conda env `funsuite-admet-ai`), which also installs the funsuite package with the `structure` extra (PIKAChU). The Chemprop ensembles and the DrugBank reference set ship inside the `admet_ai` wheel, so `funsuite setup` downloads nothing for it; it only verifies. rdkit must be the PyPI wheel in that environment: chemprop depends on `cuik_molmaker_pin`, a compiled extension linked against the libraries bundled inside the PyPI rdkit wheel, which the conda-forge build does not ship (verified 2026-09-23). `funsuite setup` stores the environment's prefix as `FUNSUITE_ADMET_AI_ENV` in every funsuite environment (T86). When it is set, `admet_predict` is taken from that environment's `bin/` only (never from `PATH`), runs with that `bin/` first on `PATH` and without the caller's `PYTHONPATH`, and the version and packages are probed with that environment's interpreter, so `funsuite bioactivity-properties`, `funsuite admet-ai` and the web runner run ADMET-AI from the root environment. Unset, the running environment must carry `admet_predict` (inside `funsuite-admet-ai`). The Snakemake rule `bioactivity_properties` declares `conda: "../envs/admet_ai.yaml"`, so `admet_predict` is on that rule's own `PATH`. The header comment of `workflow/envs/admet_ai.yaml` ("Step 4 (`funsuite bioactivity`) runs here so that the upstream `admet_predict` command is on PATH", in the old step number and command name: a comment-only edit of a rule env would rename the env Snakemake builds, so the comment changes with the env's next real spec change) holds for the rule only: it predates T86, and the CLI and the web runner reach the binary through `FUNSUITE_ADMET_AI_ENV` from any funsuite environment.

**Pre-flight.** `required_tools_for_step("bioactivity_properties")` is `["bioactivity_properties", "admet_ai"]` (Deep-PK is opt-in: `required_tools_for_step("bioactivity_properties", deeppk=True)` adds `"deeppk"`): `pikachu-chem`, then the `admet_predict` binary (in the `bin/` of `FUNSUITE_ADMET_AI_ENV` when it is set), the `admet_ai` / `chemprop` / `rdkit` / `torch` / `lightning` packages and the bundled `resources/models/admet_{classification,regression}/*.pt` and `resources/data/*.csv` files, all probed in that environment's interpreter. `funsuite bioactivity-properties`, the web runner and the Snakemake `onstart:` pre-flight verify them before any work starts and abort with a message naming `workflow/envs/admet_ai.yaml` when something is missing; nothing is downloaded or installed at run time. `--skip-admet-ai` (Snakemake: `bioactivity_properties.admet_ai.enabled: false`) removes `admet_ai` from the gate and leaves its six fields `null`; it is the only way to run Bioactivity & Properties without ADMET-AI. `deeppk` is gated only when the run asks for it (`--deeppk`, `deeppk.enabled: true`, the launcher's box; the web job verifies it before BGC Mining starts, not after hours of mining) and is checked offline: `rdkit` importable (cache keys), a `pred_type` the service accepts, an `http(s)` endpoint and a writable cache directory; the service's reachability can only be known at run time, where an unreachable service (`DeepPKUnavailableError`) is recorded per BGC and does not stop the step (T433). `funsuite setup` still installs and verifies it (opt-in governs running, never installing) and never contacts the service. Inside the step a missing binary raises `AdmetAiUnavailableError` and a missing `pikachu-chem` raises `PikachuUnavailableError`; neither is ever a silent empty result. The Snakemake gate reads the two Bioactivity & Properties switches as the rule's adapters do (T152): `deeppk.enabled` of `true` or of the strings `"true"`, `"yes"`, `"on"`, `"1"` (what `snakemake --config 'deeppk={enabled: true}'` gives) gates `deeppk` and the rule passes `--deeppk`, and `bioactivity_properties.admet_ai.enabled` of `false` or of `"false"`, `"no"`, `"off"`, `"0"` leaves `admet_ai` out and the rule passes `--skip-admet-ai`, so a boolean and its string spelling give one gate and one set of flags (`setup_tools.bioactivity_properties_options_from_config`, kept equal to the adapters by `tests/test_workflow_patterns.py`). It checks NPClassifier, ClassyFire (Chemical Classification) and Deep-PK with the `npclassifier:`, `classyfire:` and `deeppk:` sections the rules forward as flags, so a `cache_dir` (or an endpoint, or a `pred_type`) set in the workflow config that cannot work stops the run at `onstart`, naming the configured value, and not at the first job that uses it (T119; `config/README.md`).

**Logs (T119).** Chemical Structure, Chemical Classification and Bioactivity & Properties each have a logger, and each record appears once in each place it goes to. `funsuite.chemical_structure` writes to the terminal (stderr) only, in the format `[time] [INFO] [Chemical Structure] ...`; the tool log under `results/<sample>/logs/run-<timestamp>-<pid>/chemical_structure/` (the run's log directory, T129) holds the reporter's progress lines, not these records. `funsuite.chemical_classification` and `funsuite.bioactivity_properties` write to the terminal and, through `process_sample(log_file=...)` (the tool log of the run under `--log-dir`), to that file. Deep-PK's own logger, `funsuite.bioactivity_properties.deeppk`, is a child of Bioactivity & Properties', so the line that names each job (`Deep-PK job admet_<timestamp> submitted (N molecule(s), pred_type admet)`), its retries and a withheld fragment are in the same terminal output and log file as the rest of Bioactivity & Properties; `funsuite deeppk` on its own configures no handler, and lists each molecule's `job_id` in its output instead. The loggers do not propagate: PIKAChU, which RAIChU uses in Chemical Structure, calls the module-level `logging.info()`, and that call installs a handler on the root logger the first time it runs, so a logger that propagated used to print every later line a second time as `INFO:funsuite.chemical_structure:...` (from the first RAIChU structure on). A second `process_sample` in the same process (the web runner) writes to its own log file only.

---

## 2. Output Fields and Provenance

| Field | Value | Provenance (`metadata.provenance.<field>`) |
| :--- | :--- | :--- |
| `predicted_structure_smiles` | SMILES from Chemical Structure (RAIChU), copied through (a partial structure's too) | inherited from Chemical Structure |
| `structure_completeness` | the flag of the SMILES (T113, §2.1): the input record's `partial` flag as written, else Bioactivity & Properties' own RDKit check | `funsuite-heuristic:wildcard-atom` (`structure_completeness.method`) |
| `structure_scope` | the Chemical Structure record's `structure_scope`, copied through the Chemical Classification record when that is the report read (T454, `tool_scope.carried_route`): `core_scaffold` says every value below is of the predicted core scaffold, not of the final metabolite (no tailoring is modelled; the scaffold is still profiled, with the label carried); `null` for a record with no SMILES and for a report written before T454 | inherited from Chemical Structure (`funsuite-heuristic:structure-scope`) |
| `molecular_weight` | PIKAChU average mass (g/mol, 2 decimals) when a SMILES parses; else `null` | `upstream:pikachu-chem@<version>` or `not_computed` |
| `logp` | ADMET-AI `logP` (RDKit Crippen `MolLogP`) | `upstream:admet-ai@<version>` or `not_computed` |
| `tpsa` | ADMET-AI `tpsa` (RDKit `CalcTPSA`, Å²) | idem |
| `hbd`, `hba` | ADMET-AI `hydrogen_bond_donors` / `hydrogen_bond_acceptors` (RDKit `CalcNumHBD` / `CalcNumHBA`), as integers | idem |
| `qed` | ADMET-AI `QED` (RDKit `QED.qed`) | idem |
| `lipinski_violations` | `4 - Lipinski`, ADMET-AI's count of satisfied rule-of-five conditions (MolWt ≤ 500, logP ≤ 5, HBA ≤ 10, HBD ≤ 5) | idem |
| `rotatable_bonds` | always `null` (ADMET-AI has no such column) | `not_computed` |
| `antibacterial_score`, `antifungal_score`, `cytotoxic_anticancer_score`, `antiviral_score`, `immunosuppressive_score` | always `null` | `metadata.provenance.bioactivity_scores = not_computed` |
| `predicted_targets` | always `[]` | `not_computed` |
| `deeppk` | Deep-PK's answer for the SMILES (`method`, `submitted_smiles`, `pred_type`, `job_id`, `retrieved_at`, `endpoints` [{`category`, `name`, `task`, `prediction`, `probability`, `interpretation`}]); `null` when not requested (the default), no SMILES, or refused by the service | `upstream:deep-pk@<retrieval date>` or `not_computed` |
| `method` | `upstream:admet-ai@<version>` when ADMET-AI predicted the SMILES, else `upstream:pikachu-chem@<version>` when `molecular_weight` was computed, else `not_computed` | record-level label |

`metadata` also carries `source`, `chemoinformatics_engine` (`pikachu-chem@<version>` or `null`), `admet_ai` (the raw ADMET-AI row: `method`, `physchem`, `admet`, `drugbank_percentiles`; `null` when ADMET-AI did not predict the SMILES), `consensus_class` and `monomer_count` (traceability only; they drive no value) `deeppk_requested` (`true` when the run asked for Deep-PK, `false` when it did not: the record alone says "not requested" apart from "requested, no answer"; absent in reports older than T95) and, on failure, `molecular_weight_error` / `admet_ai_error` / `deeppk_error`.

### 2.1 Partial structures: a wildcard atom gets no value and is sent nowhere (T113, decision 19)
A SMILES with a wildcard (dummy) atom, which RAIChU draws for an unassigned module (Chemical Structure guide §4.4 item 6), is a fragment, not a compound: a molecular weight, a QED or a toxicity endpoint of it is not a property of any compound, and Deep-PK would hand a third-party server a string that is not a structure. Bioactivity & Properties therefore **keeps the SMILES and the flag in the record and computes or sends nothing for it**:
- `molecular_weight`, `logp`, `tpsa`, `hbd`, `hba`, `qed`, `lipinski_violations` and `deeppk` stay `null` (`not_computed`); `metadata.withheld` holds `{"molecular_weight": reason, "admet_ai": reason, "deeppk": reason}` (`admet_ai` only when the run did not skip it, `deeppk` only when it was requested; the reason reads `incomplete structure: the SMILES has <n> wildcard atom(s) (`*`), so it is a fragment and not a whole compound`). It is not a failure: there is no `molecular_weight_error`, `admet_ai_error` or `deeppk_error`.
- PIKAChU is not asked, the SMILES is left out of `admet_ai/admet_ai_input.csv`, and it is not in the Deep-PK job (`funsuite bioactivity-properties --deeppk` sends the whole structures only). `metadata.admet_ai.smiles_submitted` and `metadata.deeppk.smiles_submitted` count the whole ones; a sample whose SMILES are all partial runs neither tool and says "no predicted SMILES to submit (N partial structure(s) withheld)". The report counts them: `metadata.structures_partial`, `molecular_weights_withheld`, `admet_ai_withheld`, `deeppk_withheld`; `raichu_structures_profiled` counts whole structures only. The wrappers re-check on their own (`funsuite admet-ai` and `funsuite deeppk` report a wildcard SMILES as withheld and send nothing).
- **Older reports.** The flag is read from the input record (a Chemical Classification record copies Chemical Structure's). A record without it (a report written before T113), or with `complete`, is checked here against its SMILES with RDKit (an atom of atomic number 0), so a wildcard SMILES from an older file is not scored retroactively and the record Bioactivity & Properties writes carries the flag (`toolkit: rdkit@<version>`). Reading an older file never rewrites it; values an older Bioactivity & Properties report already holds for a wildcard SMILES stay as written until the step is re-run. The `bioactivity` pre-flight therefore verifies `rdkit` besides `pikachu-chem`.
- The web shows "Withheld" (with the reason as the tooltip and for screen readers) in the Bioactivity & Properties table, the explorer and the gallery, a "Not computed" card with a partial-structure notice in the inspector, and a summary line above the table; the chemical-space scatter says how many partial structures it does not plot. Nothing counts a withheld value as zero.

### 2.2 The Chemical Structure route: carried, not judged; no value for a route that holds no structure (T230, decisions D1 and D14)
Chemical Structure gives every BGC a route (`A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW`, `SKIP`; [Chemical Structure guide](chemical_structure.md), [design](chemical_structure_routing.md)). Bioactivity & Properties **copies** three fields from the record it reads into its own, and judges nothing:
- `structure_route`, `structure_source` (`assembled` or `none`) and `structure_route_reason` (the entry of Chemical Structure's `route_reasons` that decided the route, unchanged), read from the Chemical Classification record when that is the report Bioactivity & Properties reads (Chemical Classification copied them from Chemical Structure), from the Chemical Structure record when Snakemake hands Bioactivity & Properties the Chemical Structure report, or from a BGC Mining report's `structure_prediction`. They are `null` for a report written before the route existed (T228, T233): never inferred, never taken from `tractability_tier`; `metadata.route_counts` then reads `{"not_recorded": N}`. The TSV appends `structure_route` and `structure_source` as its last two columns (§3.2); `N/A` for such a report. The reason is the first entry of `route_reasons` that explains the route, not the first one Chemical Structure wrote (T240; the rule is in the [Chemical Classification guide §2.4d](chemical_classification.md)); a Chemical Classification record's field is copied as it is, and Chemical Structure's `route_reasons` is the full list.
- **Every Bioactivity & Properties tool is compound-level.** The PIKAChU mass, ADMET-AI and Deep-PK run **only on a non-empty, non-partial SMILES** (`tool_scope.reaches_compound_tools`, one function the whole step uses; §2.1), and **Bioactivity & Properties has no BGC-level tool today**: its five bioactivity scores and `predicted_targets` are `null` for every route (`not_computed`), so there is nothing a `SKIP` locus could be given that another route is not (the BGC-level tools of the pipeline, BGC-MAC, CHAMOIS and the class labels, are Chemical Classification's, [Chemical Classification guide §2.4d](chemical_classification.md)). The route is not an input of the rule: it adds and removes nothing that is scored, and a record that holds a SMILES is profiled whatever its route says.
- **Why the values of a route are empty.** Since T233 only an `A_ASSEMBLE` locus holds a SMILES (1 of the 116 BGCs of the author's host: demo BGC_008, a whole cyclic tetrapeptide since T238, so it has a molecular weight of 399.45 and, with ADMET-AI, a QED of 0.475). For every other known route `molecular_weight`, `logp`, `tpsa`, `hbd`, `hba`, `qed`, `lipinski_violations` and `deeppk` stay `null`, nothing is run or sent, and `metadata.withheld` holds `{"molecular_weight": reason, "admet_ai": reason, "deeppk": reason}` with the reason `route <name>: no structure is predicted for this route` (`admet_ai` only when the run did not skip it, `deeppk` only when it was requested; the pattern of §2.1). A reader can tell "no structure by design" from "the structure is partial" (`incomplete structure: ...`) and from "the tool failed" (`admet_ai_error`, `deeppk_error`). An `A_ASSEMBLE` locus that has no SMILES (RAIChU gave none) gets no route reason: the route does not explain that.
- **Counters.** `metadata.route_counts` (`{route: BGCs}`) and `metadata.route_withheld` (`{"molecular_weight": n, "admet_ai": n, "deeppk": n}`). `structures_partial`, `molecular_weights_withheld`, `admet_ai_withheld` and `deeppk_withheld` keep their meaning (a wildcard atom): the CLI and the web runner print them as "partial structure(s) withheld", so route-withheld records are counted apart.
- The web shows "Withheld" (reason as tooltip) wherever it already does for a partial structure; that includes these records, and its Deep-PK summary says "not sent (a partial structure with a wildcard atom, or a route that predicts no structure)". The pages do not read the route itself yet (cards T231, T236).

---

### 2.3 The genes a BGC is read from (T443 part b, board decision 56)

Bioactivity & Properties reads no gene: ADMET-AI and Deep-PK are given the SMILES Chemical Structure predicted, and that structure is made from the core extent of the BGC by default (`funsuite chemical-structure --gene-scope`, `docs/chemical_structure.md` §4.13; each record's `metadata.gene_scope` says what it read). The values here follow that scope with no option of their own. **The scope is carried and not chosen (T470, board decision 84, option B):** each record copies the Chemical Structure record's `metadata.gene_scope`, through the Chemical Classification record when that is the report this step reads, into `structure_gene_scope` (`tool_scope.carried_route`; the TSV's last column holds `used`, `core` or `envelope`), so a profile of a core-made SMILES says it was. `null` / `N/A` for a Chemical Structure report written before T443 part b, never inferred. This step reads no gene, has no scope option and no BGC-level tool.

### 2.4 The curated compounds: each is profiled, MIBiG's bioactivities are shown as observations (T604, board decision 68 D-C1 and D-C6)

Bioactivity & Properties runs on the **structure of record** (T602: `funsuite curated-join`, `chemical_structure/structure_of_record.json`, `docs/pipeline_five_steps.md` §5.2). For a BGC whose structure of record is `curated` (an S1 match with a structure) or `curated_analogue` (S2) the step writes one `CuratedCompoundProfile` per curated compound (`curated_compounds`, data dictionary §10.F), each with its `structure_origin`:

- **Predicted properties on the curated structure.** The PIKAChU mass, the ADMET-AI profile and, when the run asked for Deep-PK, the Deep-PK endpoints, each with the provenance of its tool. They are predictions. **A curated compound is a known, published compound, so its structure may be sent to Deep-PK** (the predicted scaffold of a curated BGC is not: D-C1). **A unique SMILES is submitted once** to ADMET-AI and to Deep-PK whatever the number of BGCs and records that hold it (a curated compound that is also another BGC's predicted structure is one submission). A structure with a wildcard atom (T113) is listed and nothing is computed or sent for it (`metadata.withheld`).
- **MIBiG's curated bioactivities** of the compound (the curated tables of T596/T597 through the match records of T601, carried by the join since T604: rule version 3) are listed as `curated_bioactivities`, each `name`, `observed` (`true`, `false` for tested and not observed, `null` for not stated) and MIBiG's `references`, labelled `observed (curated)`. They are shown whether or not any prediction exists, and they are never turned into a score; a score never replaces one. The five bioactivity propensity scores stay `not_computed` (no predictor is wired).
- **Contradictions.** `contradicts_curated` is `true` only when a predicted Deep-PK endpoint contradicts a curated observation **under an explicit mapping rule** (`TOOL_DEFAULTS["curated_bioactivity"]["contradiction_rules"]`: a MIBiG name, a Deep-PK endpoint and the predictions that agree with an observed activity). **The shipped table is empty and the step says so**: MIBiG's names (Antibacterial, Antifungal, Cytotoxic, Antitumor, Immunosuppressive, Toxic ...) are activities against organisms or cells, Deep-PK's endpoints are pharmacokinetic and organ-toxicity properties of a drug candidate in a human, and ADMET-AI's endpoints are numbers with no label; no pair measures the same property, so none is invented. Every compound has `contradicts_curated: null` ("not compared", never "agrees") with `activity_comparison.reason`, until the PI adds a rule.
- **The superseded prediction is a benchmark.** Its mass and ADMET-AI profile are computed locally (the benchmark of the structure engine needs them) and recorded in `predicted_benchmark` alone; the BGC's own `molecular_weight`, ADMET-AI fields and `deeppk` are `null` for it (`metadata.withheld` says why) and it is **never sent to Deep-PK**. The report's `metadata.curated_compounds` counts the compounds, the unique SMILES, the compounds with curated bioactivities, the contradictions and the benchmarks.

The step status (T452) gains three tallies counted in compounds (`PIKAChU`, `ADMET-AI`, `Deep-PK (curated compounds)`), so a failed tool on a curated compound degrades the step. `curated_compound_properties.tsv` (data dictionary §10.I) lists one row per compound.

## 3. Deliverables & Output Schema

On every execution, Bioactivity & Properties exports into `<sample_dir>/bioactivity_properties/`:

### 3.1 JSON Database: `bioactivity_properties.json`
Top-level container conforming to `BioactivityPropertiesReport` (values below are from a live run of admet_ai 2.0.1 on the Gly-Ala dipeptide, 2026-09-23):
```json
{
  "sample_id": "GCA_014839625.1",
  "created_at": "2026-09-23T07:29:58.412000+00:00",
  "total_evaluated_bgcs": 121,
  "predictions": [
    {
      "bgc_id": "BGC_013_WIWV01000006.1",
      "predicted_structure_smiles": "NCC(=O)NC(C)C(=O)O",
      "structure_route": "A_ASSEMBLE",
      "structure_source": "assembled",
      "structure_route_reason": {
        "code": "integrity_not_assessed",
        "gate": "G2",
        "core": null,
        "message": "catalytic integrity of the NRPS domains is not assessed (antiSMASH's active-site finder covers PKS, thioesterase and p450 only)"
      },
      "molecular_weight": 146.15,
      "logp": -1.4656,
      "tpsa": 92.42,
      "hbd": 3,
      "hba": 3,
      "rotatable_bonds": null,
      "qed": 0.4531041896404298,
      "lipinski_violations": 0,
      "antibacterial_score": null,
      "antifungal_score": null,
      "cytotoxic_anticancer_score": null,
      "antiviral_score": null,
      "immunosuppressive_score": null,
      "predicted_targets": [],
      "method": "upstream:admet-ai@2.0.1",
      "metadata": {
        "source": "BioactivityPropertiesPredictor",
        "chemoinformatics_engine": "pikachu-chem@1.1.6",
        "admet_ai": {
          "method": "upstream:admet-ai@2.0.1",
          "physchem": {
            "molecular_weight": 146.146, "logP": -1.4656, "hydrogen_bond_acceptors": 3.0,
            "hydrogen_bond_donors": 3.0, "Lipinski": 4.0, "QED": 0.4531041896404298,
            "stereo_centers": 1.0, "tpsa": 92.42, "PAINS_alert": 0.0, "BRENK_alert": 0.0, "NIH_alert": 0.0
          },
          "admet": {"AMES": 0.1, "BBB_Martins": 0.4, "hERG": 0.05, "Caco2_Wang": -5.9, "...": "41 TDC endpoints"},
          "drugbank_percentiles": {"AMES_drugbank_approved_percentile": 8.5, "...": "one per prediction column"}
        },
        "consensus_class": "NRPS",
        "monomer_count": 2,
        "provenance": {
          "molecular_weight": "upstream:pikachu-chem@1.1.6",
          "logp": "upstream:admet-ai@2.0.1",
          "tpsa": "upstream:admet-ai@2.0.1",
          "hbd": "upstream:admet-ai@2.0.1",
          "hba": "upstream:admet-ai@2.0.1",
          "rotatable_bonds": "not_computed",
          "qed": "upstream:admet-ai@2.0.1",
          "lipinski_violations": "upstream:admet-ai@2.0.1",
          "bioactivity_scores": "not_computed",
          "predicted_targets": "not_computed"
        }
      }
    }
  ],
  "bioactivity_tsv_path": ".../bioactivity_properties/bioactivity_predictions.tsv",
  "metadata": {
    "source_file": ".../chemical_classification/chemical_classification.json",
    "chemoinformatics_engine": "pikachu-chem@1.1.6",
    "admet_ai": {
      "enabled": true,
      "version": "2.0.1",
      "method": "upstream:admet-ai@2.0.1",
      "command": "/.../envs/funsuite-admet-ai/bin/admet_predict --data_path .../admet_ai/admet_ai_input.csv --save_path .../admet_ai/admet_ai_predictions.csv --smiles_column smiles",
      "input_csv": ".../bioactivity_properties/admet_ai/admet_ai_input.csv",
      "output_csv": ".../bioactivity_properties/admet_ai/admet_ai_predictions.csv",
      "smiles_submitted": 12,
      "smiles_predicted": 12,
      "failures": {}
    },
    "raichu_structures_profiled": 12,
    "molecular_weights_computed": 12,
    "admet_ai_profiles": 12,
    "not_computed": ["rotatable_bonds", "antibacterial_score", "antifungal_score",
                     "cytotoxic_anticancer_score", "antiviral_score", "immunosuppressive_score",
                     "predicted_targets"]
  }
}
```
The Deep-PK part of the same report (`--deeppk` was given) is shown in [§3.4](#34-deep-pk-block); without `--deeppk` it is `null` and marked "not requested". With `--skip-admet-ai`, `metadata.admet_ai` is `{"enabled": false, "smiles_submitted": 0, "smiles_predicted": 0, "failures": {}, "reason": "skipped (...)"}`, every record's `admet_ai` is `null`, the six fields are `null` / `not_computed` and `not_computed` lists all seven physicochemical fields. A SMILES ADMET-AI could not parse appears in `metadata.admet_ai.failures` and in that record's `metadata.admet_ai_error`.

### 3.2 Tabular Summary: `bioactivity_predictions.tsv`
Standardized 22-column tab-delimited file (`structure_completeness`, column 17, was added by T113; `structure_route` and `structure_source`, by T230; `wildcard_status` and `structure_scope`, by T454; the last column, `structure_gene_scope` (`core` or `envelope`, the genes the SMILES was made from, carried: §2.3), by T470: every earlier column keeps its place and name). `molecular_weight`, `logp`, `tpsa`, `hbd`, `hba`, `qed` and `lipinski_violations` hold a value when the corresponding tool produced one; `rotatable_bonds` and columns 11-16 are always `N/A`. The last column, `structure_completeness` (T113), is `complete` or `partial` (a SMILES with a wildcard atom: every value column is then `N/A` because nothing was computed or sent, see §2.1) or `N/A` (no SMILES, or not assessed). The TSV does not carry provenance or the withheld reasons; consult the JSON record.
1. `bgc_id`
2. `predicted_structure_smiles`
3. `molecular_weight`
4. `logp`
5. `tpsa`
6. `hbd`
7. `hba`
8. `rotatable_bonds`
9. `qed`
10. `lipinski_violations`
11. `antibacterial_score`
12. `antifungal_score`
13. `cytotoxic_anticancer_score`
14. `antiviral_score`
15. `immunosuppressive_score`
16. `predicted_targets`
17. `structure_completeness`
18. `structure_route` (T230: the Chemical Structure record's locus route, `A_ASSEMBLE` ... `SKIP`, or `N/A` for a report written before the route existed; where it is not `A_ASSEMBLE`, columns 2-16 are `N/A` because the route holds no structure and the JSON record's `metadata.withheld` says so)
19. `structure_source` (T230: `assembled` or `none`, or `N/A` for a report written before T233)
20. `wildcard_status` (T454: the wildcard check in its precise words, `no_wildcards` or `has_wildcards`; `structure_completeness` in column 17 is kept, `complete` / `partial`; `N/A` when there is no SMILES or it was not assessed)
21. `structure_scope` (T454, board decision 56 Q9.2: `core_scaffold` says columns 3-16 are the properties of the **predicted core scaffold** (no tailoring reaction is modelled), not of the final metabolite; `tailored_product` is in the contract and no version writes it; `N/A` when there is no SMILES and for a report written before T454, never inferred)

### 3.3 Raw ADMET-AI files: `admet_ai/`
`admet_ai_input.csv` (one `smiles` column, the unique whole SMILES submitted; a partial structure is never written to it, §2.1) and `admet_ai_predictions.csv` (the upstream output, unchanged: SMILES, 11 physicochemical columns, 41 ADMET endpoints, 52 DrugBank percentile columns) are kept next to the reports for reproducibility.

### 3.4 Deep-PK block
Values below are from the live run of `funsuite bioactivity-properties` on GCA_014839625.1 (2026-09-28, when Deep-PK still ran by default: today that run is `funsuite bioactivity-properties --deeppk`): the 11 unique Chemical Structure SMILES went out as one job, answered in 127.5 s, and all 13 records with a SMILES got 73 endpoints (four shown). ADMET-AI's `logp` of the same record is -1.0084; Deep-PK's own `Log(P)` endpoint says -0.58, and both are kept.
```json
{
  "bgc_id": "BGC_011_WIWV01000021.1",
  "predicted_structure_smiles": "O=C1C([*])N1",
  "logp": -1.0084000000000002,
  "method": "upstream:admet-ai@2.0.1",
  "deeppk": {
    "method": "upstream:deep-pk@2026-09-28",
    "submitted_smiles": "O=C1C([*])N1",
    "pred_type": "admet",
    "job_id": "admet_1790619806.5123587",
    "retrieved_at": "2026-09-28T18:25:33.036773+00:00",
    "endpoints": [
      {"category": "Absorption", "name": "Caco-2 (logPaap)", "task": "regression",
       "prediction": -4.64, "probability": null, "interpretation": "None"},
      {"category": "Distribution", "name": "Blood-Brain Barrier", "task": "classification",
       "prediction": "Penetrable", "probability": 0.843, "interpretation": "Penetrable  (High Confidence)"},
      {"category": "Toxicity", "name": "hERG Blockers", "task": "classification",
       "prediction": "Safe", "probability": 0.0, "interpretation": "Safe  (High Confidence)"},
      {"category": "General Properties", "name": "Log(P)", "task": "regression",
       "prediction": -0.58, "probability": null, "interpretation": "Proper Value: 0 to 3 log mol/L"}
    ]
  },
  "metadata": {"provenance": {"logp": "upstream:admet-ai@2.0.1", "deeppk": "upstream:deep-pk@2026-09-28", "...": "..."}}
}
```
and in the report's `metadata`:
```json
"deeppk": {
  "enabled": true,
  "smiles_submitted": 11,
  "smiles_predicted": 11,
  "endpoint": "https://biosig.lab.uq.edu.au/deeppk/api/predict",
  "pred_type": "admet",
  "methods": ["upstream:deep-pk@2026-09-28"],
  "jobs": [{"job_id": "admet_1790619806.5123587", "molecules": 11, "status": "done", "seconds": 127.5, "records": 11}],
  "requests_sent": 5,
  "cache_hits": 0,
  "failures": []
},
"deeppk_profiles": 13
```
`smiles_submitted` counts the unique SMILES asked about (spellings included); the `molecules` of each job counts what was sent, which is fewer when two spellings were one molecule (T119: a report whose BGCs spell one molecule two ways shows `smiles_submitted: 2`, `jobs: [{..., "molecules": 1}]`, and both BGCs carry the same `endpoints` and `job_id`, the second with `submitted_smiles` of the first). A second run on the same SMILES sent nothing (`funsuite deeppk --input .../chemical_classification.json`: 11 cache hits, 0 requests). Without `--deeppk` (the default), `metadata.deeppk` is `{"enabled": false, "smiles_submitted": 0, "smiles_predicted": 0, "reason": "not requested (opt-in: --deeppk / deeppk.enabled: true / the web launcher's Deep-PK box): no SMILES was sent"}`, every record's `deeppk` is `null` and its `metadata.deeppk_requested` is `false`; the web views then say "Deep-PK was not requested", never zeros. A molecule the service refused, or that a failed service left without an answer, is listed in `metadata.deeppk.failures` (`stage`, `smiles`, `message`, `job_id`) and in that record's `metadata.deeppk_error`, once per spelling (the other spellings' message ends `(this molecule was submitted once, as '<spelling>')`). The Deep-PK endpoints are not written to the TSV.

**A failed service (T433, decision 53; run of 2026-10-23 on `NC_007199.1`, Deep-PK pointed at a closed local port, `--deeppk-retries 1`).** `funsuite bioactivity-properties --deeppk --deeppk-endpoint http://127.0.0.1:9/deeppk/api/predict` exits 0 and writes the report: `metadata.deeppk` is `{"enabled": true, "endpoint": "http://127.0.0.1:9/deeppk/api/predict", "smiles_submitted": 1, "smiles_predicted": 0, "jobs": [{"job_id": null, "status": "failed", ...}], "failures": [{"stage": "deeppk", "smiles": "C[C@H](NC(=O)...", "message": "Deep-PK at http://127.0.0.1:9/deeppk/api/predict gave no usable answer to the submission after 1 attempt(s): URLError: <urlopen error [Errno 61] Connection refused>. Check that the service is up ...", "job_id": null}], "error": "<the same message>"}`, and the record of BGC_008 keeps `molecular_weight` 399.45, `qed` 0.4752 and `method: upstream:admet-ai@2.0.1` with `deeppk: null`, `metadata.deeppk_requested: true` and `metadata.deeppk_error` = that message. The web's Bioactivity & Properties page and the cluster's tab say `Deep-PK: Failed` with it (T429).

**In the web (T95).** The launcher has a *Predict pharmacokinetics/toxicity with Deep-PK (sends predicted structures to an external server)* box, unticked by default and reset by *Defaults*; its status line shows whether the server passes the offline pre-flight (`GET /api/tools/availability` → `deeppk`, which never contacts the service) and the launch is blocked while a ticked box could not run. The start request carries it as the JSON boolean `deeppk` (anything else is a `400`; the launcher never sends an endpoint or a cache path). The job verifies Deep-PK before BGC Mining starts, runs it after ADMET-AI in Bioactivity & Properties, and shows a **Deep-PK** card: `bypassed` ("Not requested: no SMILES was sent to the Deep-PK server") when unticked, `completed` with "N of M SMILES predicted by Deep-PK, K cached, job <id> in S s" (artifact: `bioactivity_properties/bioactivity_properties.json`, the file that holds the answers), or `failed` with the recorded reason when the service could not be used (`metadata.deeppk.error`; T433, decision 53): the job does not fail because of Deep-PK alone, the step's report is written, the PIKAChU and ADMET-AI cards complete and the completion dialog counts the failed card. In the inspector's Bioactivity & Properties tab a *Deep-PK* card lists the endpoints grouped by Deep-PK's own categories (Absorption, Distribution, Metabolism, Excretion, Toxicity, General Properties) with prediction, probability and interpretation exactly as returned, apart from ADMET-AI's values, and is drawn only when Deep-PK answered. Where there is no block the tab draws no card (T429, below): *not requested* (the default) is one plain line, and *requested but not predicted* (with the service's reason), *not sent* (a partial structure or a route with no structure, with the recorded reason), *no predicted structure* and, for a report older than T95, *no answer* with the note that the record gives no reason are listed with their state word. The Bioactivity & Properties page says the same once for the whole sample.

**What the web shows when a tool gave a result nothing (T429, decision 52).** A card, chart, column or table of this step is drawn only for a tool that answered, and every other state is said with the tool's name, a state word and the reason the step recorded, in its own words (`web/src/utils/toolStates.ts`; the full table of state words is in `docs/chemical_classification.md`, *What the web shows when a tool gave a result nothing*). The tools: PIKAChU (the molecular weight: `molecular_weight`, `metadata.molecular_weight_error`, `metadata.withheld.molecular_weight`), ADMET-AI (LogP, TPSA, HBD/HBA, QED, Lipinski: `metadata.admet_ai_error`, which since T429 also says `skipped (--skip-admet-ai / bioactivity_properties.admet_ai.enabled: false)` on each record that would have reached it, and `metadata.withheld.admet_ai`), Deep-PK (opt-in) and the bioactivity propensity scores and predicted targets (*Not computed: no bioactivity predictor is wired*). The **Bioactivity & Properties page** has one statement per tool for the whole sample, a table whose cells print a state word (one word across the five value columns of a cluster that was not asked) and no column, plot or radar nobody can fill; the **cluster tab** (the BGC page's Bioactivity & Properties tab; `web/src/components/bioactivity/`) is two tables and lists the tools that failed once, in one box. The first is **one table of the local properties of the compounds of the structure of record**: a row for each curated compound (§2.4) or, for any other cluster, one row for its predicted structure, and a column (MW in Da, LogP, TPSA in Å², HBD, HBA, RotB, QED, Lipinski violations) only where some compound has a value, so no `N/A` tile and no empty column is drawn and nothing is rated in the browser. MIBiG's curated bioactivities are a column only where MIBiG records some, as a count that links to the Chemical Structure tab (which lists them); a comparison of a prediction with an observation is said only for a compound a rule compared (a `null` `contradicts_curated` is *not compared* and says nothing), and a compound MIBiG records no bioactivity for says nothing of it. The second is **every Deep-PK endpoint** (all 73, as the user chose on 2026-11-08), in the service's own categories (Absorption 8, Distribution 5, Metabolism 13, Excretion 3, Toxicity 35, General Properties 9), a compact table for each with a row for each endpoint and a column for each compound that has an answer, each value as the service gave it (its word or number, its probability where it gives one, the confidence words or reading its interpretation adds). One short line labels them as the predictions of a REST service, not reproducible; where the structure went, the method and the retrieval date are that line's tooltip. A compound the run asked Deep-PK about and that has no answer is one line with the recorded reason; Deep-PK not asked says nothing here. A curated cluster's Deep-PK answers are those of its compounds (`curated_compounds[].deeppk`); its BGC-level `deeppk` is `null` by design, so before 2026-11-08 the tab drew nothing of them.

---

## 4. Command-Line Execution Reference

**Environment.** `funsuite setup` creates the ADMET-AI environment (`funsuite-admet-ai`, from `workflow/envs/admet_ai.yaml`) during installation and stores its prefix as `FUNSUITE_ADMET_AI_ENV` in the root environment, which reaches ADMET-AI through it (run `conda deactivate && conda activate funsuite-bgc-np` after setup: conda sets stored variables on activation only, and a second plain `conda activate` of the active environment changes nothing):

```bash
funsuite setup --tools bioactivity                            # installation: creates funsuite-admet-ai (admet-ai==2.0.1, weights in the wheel), stores FUNSUITE_ADMET_AI_ENV
conda deactivate && conda activate funsuite-bgc-np            # the stored variable is set on activation only
funsuite setup --check-only --tools admet_ai                  # verification only, through FUNSUITE_ADMET_AI_ENV
conda run -n funsuite-admet-ai admet_predict --help          # the upstream CLI (flags verified 2026-09-23)
```

**Pre-flight.** `funsuite bioactivity-properties` verifies `pikachu-chem` and (unless `--skip-admet-ai`) ADMET-AI before any work and aborts with a `funsuite setup` / `workflow/envs/admet_ai.yaml` instruction if something is missing. The web runner and the Snakemake `onstart:` pre-flight apply the same gate (`bioactivity_properties.admet_ai.enabled: false`, or the string `"false"` that `--config` gives, drops it and passes `--skip-admet-ai`; `deeppk.enabled: true`, or the string `"true"`, adds `deeppk` to the gate and passes `--deeppk`).

Bioactivity & Properties accepts a sample results directory or one of the BGC Mining, Chemical Structure or Chemical Classification JSON reports. There is no "feature file" mode: any other input is rejected with a usage error (and `funsuite_bgc_np.prediction.predict_bioactivity` raises `ValueError`).

**Input report and exit status (T136).** A sample directory is read from `chemical_classification/chemical_classification.json`, else `chemical_structure/chemical_structure.json`, else `chemical_structure/fungi_bgc_consolidated_with_structures.json`, else `consolidated/fungi_bgc_consolidated.json`; a file path is read as given. Bioactivity & Properties needs only the SMILES, the class string and the structure flag of each record, so a Chemical Structure report gives the same values as a Chemical Classification report (the Snakemake rule passes the Chemical Structure report, with Chemical Classification's beside it). What the command does with each input:

| Input | Exit | What is said |
| :--- | :--- | :--- |
| a sample directory with none of the four reports | 2 | `funsuite: error: No report in <dir>: looked for <the four files>. Run `funsuite chemical-classification <dir>` first ...`; no traceback, no run directory, nothing written |
| a file that is not JSON, JSON that is not an object, an object with no `classifications`, `predictions` or `bgcs` list, or a list whose entries are not objects | 2 | `funsuite: error: Cannot read <file> as a JSON report: ...` or `<file> is not a FunSuite report: expected ...; its keys are: ...` |
| a Chemical Structure report with no `chemical_classification/chemical_classification.json` in the sample | 0 | one `[WARNING] [Bioactivity & Properties]` line: the file read, the Chemical Classification report that is missing, `funsuite chemical-classification <dir>`; the values do not change (the Chemical Structure report carries the same SMILES), the sample has no Chemical Classification report |
| a BGC Mining report with no Chemical Classification report in the sample | 0 | one `[WARNING] [Bioactivity & Properties]` line: the file read, the report(s) missing and the command(s) that write them, and how many BGCs carry a predicted structure: the molecular weight, the ADMET-AI profile and the Deep-PK endpoints stay null for the rest |
| a report with 0 BGCs | 0 | `0 BGCs in <file>: nothing to profile (a genome with no BGC is a result, not an error: exit status 0)` instead of `Bioactivity & Properties complete`; the report is written with `total_evaluated_bgcs: 0` |
| a report with BGCs and no predicted structure | 0 | `Bioactivity & Properties complete: N BGC(s) processed; ...` and `0 of N BGC(s) have a predicted structure: ADMET-AI and PIKAChU had nothing to profile` (the engines this run uses are named, Deep-PK only with `--deeppk`) |

Exit 2 is the usage-error status `funsuite chemical-structure` already uses for a missing input; it is raised before the pre-flight and any work. Exit 0 for a genome with no BGC is intended: the web app shows a zero-BGC dataset as a truthful state, and the web runner and Snakemake reach this case with the Chemical Classification report of a report with no BGC. `BioactivityPropertiesPredictor.process_sample` raises `funsuite_bgc_np.step_reports.ReportInputError` (a `ValueError`) for the first two rows, before it writes anything. Exit 1 stays for a failed run (ADMET-AI failing). An unreachable Deep-PK service is not one (T433): the command exits 0, writes the report, and its last line says `DEEP-PK FAILED` with the service's message and that each record's `metadata.deeppk_error` holds it.

```bash
# Standard invocation on a sample results directory (root environment; ADMET-AI through FUNSUITE_ADMET_AI_ENV):
funsuite bioactivity-properties results/GCA_014839625.1

# The ADMET-AI run is bounded by --timeout-min (default 1440 min, `timeouts.bioactivity_properties` for Snakemake;
# Deep-PK keeps its own --deeppk-timeout / --deeppk-job-timeout): past it the command fails (T88).
funsuite bioactivity-properties results/GCA_014839625.1 --timeout-min 120

# Every available CPU by default (T100): admet_predict's torch/OpenMP/BLAS pools run with --cpus
# threads (Deep-PK is a REST call, PIKAChU takes none). --num-workers on `funsuite admet-ai` is a
# different thing (data-loader processes) and is never derived from --cpus. --cpus N caps it.
funsuite bioactivity-properties results/GCA_014839625.1 --cpus 4

# Direct custom paths:
funsuite bioactivity-properties results/GCA_014839625.1/chemical_structure/chemical_structure.json \
    --output results/GCA_014839625.1/bioactivity_properties/bioactivity_properties.json \
    --output-tsv results/GCA_014839625.1/bioactivity_properties/bioactivity_predictions.tsv

# Without ADMET-AI (no funsuite-admet-ai env, offline hosts): PIKAChU molecular weight only,
# logp/tpsa/hbd/hba/qed/lipinski_violations stay null (not_computed).
funsuite bioactivity-properties results/GCA_014839625.1 --skip-admet-ai

# Default: no Deep-PK. Nothing leaves the machine, every deeppk block is null and the report
# says "not requested" (there is no --skip-deeppk any more: it exits 2 and names --deeppk).
funsuite bioactivity-properties results/GCA_014839625.1

# Opt in to Deep-PK: SENDS the unique predicted SMILES to the University of Queensland server
# (biosig.lab.uq.edu.au/deeppk; stored data deleted 7 days after the results are ready):
funsuite bioactivity-properties results/GCA_014839625.1 --deeppk

# Deep-PK settings, honoured only with --deeppk (defaults: pred_type admet = all 73 endpoints,
# poll every 30 s, 1800 s deadline):
funsuite bioactivity-properties results/GCA_014839625.1 --deeppk --deeppk-pred-type toxicity \
    --deeppk-poll-interval 60 --deeppk-job-timeout 3600 --deeppk-cache-dir /scratch/deeppk-cache

# Standalone Deep-PK on one SMILES or on any BGC Mining, Chemical Structure or Chemical Classification report (JSON to stdout or --output):
funsuite deeppk --smiles "CC(=O)Oc1ccccc1C(=O)O"
funsuite deeppk --input results/GCA_014839625.1/chemical_structure/chemical_structure.json \
    --output results/GCA_014839625.1/bioactivity_properties/deeppk_results.json

# Standalone ADMET-AI on one SMILES or on any BGC Mining, Chemical Structure or Chemical Classification report (JSON to stdout or --output):
funsuite admet-ai --smiles "NC(Cc1ccccc1)C(=O)O"
funsuite admet-ai --input results/GCA_014839625.1/chemical_structure/chemical_structure.json \
    --output results/GCA_014839625.1/bioactivity_properties/admet_ai_results.json --workdir results/GCA_014839625.1/bioactivity_properties/admet_ai

# Snakemake (the rule creates the environment from workflow/envs/admet_ai.yaml):
snakemake --use-conda --cores 4 results/GCA_014839625.1/bioactivity_properties/bioactivity_properties.json
```

The `funsuite deeppk` payload lists one entry per unique SMILES (`smiles`, the `deeppk` block fields, `endpoint_url`, `from_cache`) plus `failures` (molecules the service refused or could not process, with its message and job id), `jobs` (id, molecule count, status, seconds), `requests_sent` and `cache_hits`; the process exits 1 when the service is unreachable or no SMILES was predicted.

The `funsuite admet-ai` payload lists one entry per unique SMILES (`smiles`, `method`, `physchem`, `admet`, `drugbank_percentiles`) plus `failures` (SMILES RDKit rejected, with the reason), the `admet_ai` version, the exact command and the CSV paths; the process exits 1 when no SMILES could be profiled.

### Programmatic Python API
```python
from pathlib import Path
from funsuite_bgc_np.bioactivity_properties import BioactivityPropertiesPredictor

predictor = BioactivityPropertiesPredictor()          # skip_admet_ai=True leaves its fields null; deeppk=True opts in to Deep-PK (sends the SMILES out)
report = predictor.process_sample(
    input_path=Path("results/GCA_014839625.1"),
)

print(f"BGCs processed: {report.total_evaluated_bgcs}")
print(f"PIKAChU molecular weights: {report.metadata['molecular_weights_computed']}")
print(f"ADMET-AI profiles: {report.metadata['admet_ai_profiles']} ({report.metadata['admet_ai'].get('version')})")
print(f"Deep-PK profiles: {report.metadata['deeppk_profiles']} ({report.metadata['deeppk'].get('methods')})")
```

---

## 5. Verified upstream contract (admet_ai 2.0.1)

Checked on 2026-09-23 against the wheel (`admet_ai/admet_predict.py`, `admet_model.py`, `physchem.py`, `utils.py`), `admet_predict --help` in `workflow/envs/admet_ai.yaml`, and one live prediction:

- `admet_predict` is a `tapify` command over `admet_ai.admet_predict.admet_predict`: `--data_path <csv>` (required), `--save_path <csv>` (default: overwrite the input), `--smiles_column <name>` (default `smiles`), `--models_dir`, `--drugbank_path`, `--atc_code`, `--num_workers` (data-loader workers, 0 on CPU), `--include_physchem` (boolean, default true). Rows without a SMILES are dropped and the SMILES becomes the index, so the output starts with the SMILES column.
- Output columns, in order: `smiles`; the physicochemical block computed with RDKit (`molecular_weight`, `logP`, `hydrogen_bond_acceptors`, `hydrogen_bond_donors`, `Lipinski`, `QED`, `stereo_centers`, `tpsa`, `PAINS_alert`, `BRENK_alert`, `NIH_alert`; there is no rotatable-bonds column); 41 TDC ADMET endpoints (`AMES`, `BBB_Martins`, `Bioavailability_Ma`, `CYP*`, `Carcinogens_Lagunin`, `ClinTox`, `DILI`, `HIA_Hou`, `NR-*`, `PAMPA_NCATS`, `Pgp_Broccatelli`, `SR-*`, `Skin_Reaction`, `hERG`, `Caco2_Wang`, `Clearance_Hepatocyte_AZ`, `Clearance_Microsome_AZ`, `Half_Life_Obach`, `HydrationFreeEnergy_FreeSolv`, `LD50_Zhu`, `Lipophilicity_AstraZeneca`, `PPBR_AZ`, `Solubility_AqSolDB`, `VDss_Lombardo`); then one `<column>_drugbank_approved_percentile` per prediction column (52 in total): 105 columns.
- A SMILES RDKit cannot parse is filtered out before prediction (`ADMETModel._filter_valid_molecules`, with a "invalid molecules removed" warning on stdout) and its row comes back with every prediction column empty; FunSuite reports it as a failure and fills nothing.
- Live run (Gly-Ala, `NCC(=O)NC(C)C(=O)O`): `molecular_weight` 146.146, `logP` -1.4656, HBA 3, HBD 3, `Lipinski` 4, `QED` 0.4531, `stereo_centers` 1, `tpsa` 92.42, no PAINS / BRENK / NIH alert; PIKAChU's mass for the same SMILES is 146.15.
- ADMET-AI v2 uses Chemprop v2 models retrained from scratch; the upstream README states that its predictions do not exactly match the ADMET-AI v1 models behind the paper and the public web server.

---

## 6. Verified upstream contract (Deep-PK web service)

Checked on 2026-09-28 against the API page (<https://biosig.lab.uq.edu.au/deeppk/api_docs>), the Help, Theory, Prediction and Privacy pages, the two upstream sample scripts (Bitbucket snippet `ascherslab/Bz6e4b`: `deeppk_api_post.py`, `deeppk_api_get.py`, 2022-12-27) and live calls; the raw answers are in `tests/fixtures/deeppk/` with their provenance:

- **Submission**: `POST https://biosig.lab.uq.edu.au/deeppk/api/predict`, `multipart/form-data`, with `smiles` (one SMILES) or `smiles_file` (a file whose first line is the header `SMILES`, as the site's `sample.smi`), plus `pred_type`. Only the lower-case `absorption`, `distribution`, `metabolism`, `excretion`, `toxicity` and `admet` are accepted: the documented default spelling `ADMET` gets `HTTP 400 {"message": {"pred_type": "Choose a prediction type among [...]"}}`. The answer is `{"job_id": "admet_<timestamp>"}`; an input with no molecule the service accepts gets `HTTP 200 {"ERROR": "No valid molecules were provided. Or your input is not in the requested format"}` and no job. The API page and the post script name the optional contact field differently (`email` / `email_address`); FunSuite sends none.
- **Polling**: `GET` on the same URL with the form body `job_id=<id>` (what the upstream `requests.get(URL, data=params)` sends). A query string `?job_id=` and an unknown job id both get `HTTP 500 {"message": "Internal Server Error"}`. A queued or running job answers `{"status": "running"}`, a failed one `{"status": "ERROR while running!"}`.
- **Answer**: a JSON *string* holding a JSON object with one record per molecule, keyed `"0"`, `"1"`, ... in submission order. Each record echoes the submitted `SMILES` verbatim (not canonicalised) and has, per endpoint, `[<Category>/<Endpoint>] Predictions` (number or label), `... Probability` (classification endpoints only) and `... Interpretation` (text, sometimes with HTML line breaks, `"None"` when there is none). This differs from the example on the API page (flat `Predictions_absorption_caco_2`-style keys). `pred_type=admet` returns all 73 endpoints: Absorption 8, Distribution 5, Metabolism 13, Excretion 3, Toxicity 35, General Properties 9 (49 with a probability, 24 without). There is no unit, task or version field; the task is recorded from the presence of a probability, and the provenance label carries the retrieval date.
- **Failures**: one invalid SMILES in a `smiles_file` makes the whole job end with `ERROR while running!` (after 3-3.5 minutes), so FunSuite re-submits a failed job's molecules one at a time and records only the ones the service refuses.
- **Timing and limits**: 66-75 s for one molecule and 111 s for two, from submission to answer. No rate limit or API batch limit is published; the web form accepts "up to 2,000 molecules", FunSuite's chunk size. FunSuite sends requests one at a time, polls every 30 s and spaces submissions at least 5 s apart. Two spellings of aspirin gave identical values for all 73 endpoints, so answers are cached by RDKit canonical SMILES, and the spellings of one molecule in a run are submitted once (T119).
- **Terms**: the home page states "This website is free for all users" and the API page offers the API "to help users in integrating Deep-PK into their research pipelines"; no terms of use restricting automated access were found on the site. The privacy page (policy of 2024-02-14) lists the submitted molecules among the collected data and says collected data are deleted 7 days after the results are ready.


## Status level (T452)

Bioactivity & Properties (`funsuite bioactivity-properties`) ends with one status level, `complete`, `degraded` or `failed`, written to its report as `step_status` and printed where the step ends
(`✓ ... complete`, `⚠ ... degraded — <tool> answered N of M BGCs (<recorded reason>)`, `✗ ... failed`; also appended to the run's
`<step id>/step_status.log`). The tools it counts: PIKAChU (molecular weight) and ADMET-AI (each BGC with a whole predicted SMILES) and Deep-PK (opt-in). A tool the run did not ask for (an opt-in tool left off, `--skip-<tool>`) is `not_requested`
and never degrades the step; the counts and reasons come only from what the step already records, and a report written before the field has no status
(the web says "not recorded", never `complete`). The exit code is unchanged: a degraded step is not a failure. A Deep-PK failure (decision 53) is recorded per BGC and the step still writes its report: the step is `degraded`, not `failed`, and exits 0 as before. Deep-PK is a REST service: each answer carries `deeppk.response` (`reproducible: false`, the host, the HTTP status, `response_sha256` of the final poll's response as received, the `Server` header); the API states no version, so `service_version` is `null`. The rule, the REST labels and the
fields are in `docs/pipeline_five_steps.md` §5.1 and `docs/data_dictionary.md` §13.
