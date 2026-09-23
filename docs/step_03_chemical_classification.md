# Step 3: Chemical Classification

## 1. Overview & Architecture

Step 3 of **FunSuite-BGC-NP** consumes the Step 2 predictions (`structures/step2_predictions.json`, or the Step 1 `consolidated/fungi_bgc_consolidated.json` when Step 2 output is absent) and writes one `ChemicalClassification` record per BGC. Four sources fill the record; every other field is left `null` and declared as such in `metadata.provenance`:

| Field(s) | Producer | Provenance |
| :--- | :--- | :--- |
| `bgc_mac_prediction`, `bgc_mac_probabilities` | BGC-MAC ensemble (`BgcMacMapRunner`, upstream EvoCatalysis code run in-process) on the BGC's regional GenBank file | BGC-MAC model output, `metadata.provenance.bgc_mac = upstream:bgc-mac@zenodo-20688675`; `null` (`not_computed`) with `--skip-bgc-mac` or whenever upstream produced no value, with the reason in the report's `metadata.bgc_mac_warnings` |
| `mibig_chemical_class` | Copied verbatim from the Step 1 `mibig_top_hit.product_class` | Step 1 MIBiG top hit; `null` when the BGC has no MIBiG hit |
| `funsuite_rule_based_class` | `rule_based_class()`: a string rule over the Step 1 consensus class | `method: funsuite-heuristic:class-rule`; `null` (`not_computed`) outside the rule |
| `classyfire_kingdom` / `_superclass` / `_class` / `_subclass` | none | always `null`; `metadata.provenance.classyfire = not_computed` |
| `npclassifier_pathway` / `_superclass` / `_class` | `NPClassifierClient` (`npclassifier.py`, T38): one `GET /classify?smiles=` to the NPClassifier REST service per unique Step 2 `predicted_structure_smiles`, cached on disk | NPClassifier service answer, `metadata.provenance.npclassifier = upstream:npclassifier@<retrieval date>`, verbatim lists and `isglycoside` in `metadata.npclassifier`; `null` (`not_computed`) when the BGC has no SMILES, with `--skip-npclassifier`, or when the service failed after bounded retries, with the reason in the report's `metadata.npclassifier_warnings` |
| `scaffold_family`, `confidence` | none | always `null`; `metadata.provenance.scaffold_family = not_computed` |

**NPClassifier is the only external chemical-taxonomy service Step 3 calls, and it is called with the predicted SMILES, never with the consensus class.** Earlier versions filled the ClassyFire and NPClassifier fields from an if/elif table keyed on the consensus class and attached hard-coded confidence values; that output was not produced by either tool and has been removed. The ClassyFire fields remain in the schema, always `null`, until a real ClassyFire adapter exists (T39).

```
   Step 2 predictions (step2_predictions.json)   or   Step 1 consolidated report
                                   │
                                   ▼
         ┌──────────────────────────────────────────────────┐
         │          Step3ChemicalClassifier                 │
         │  • BGC-MAC ensemble on the regional GenBank      │
         │  • MIBiG top-hit class copied from Step 1        │
         │  • FunSuite rule-based class (consensus string)  │
         │  • NPClassifier REST call per unique SMILES      │
         │  • ClassyFire slots: not_computed                │
         └─────────────────────────┬────────────────────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    ▼                             ▼
       [step3_classification.json]   [chemical_classification.tsv]
       • Full structured report      • 16 tabular columns (incl. `method`)
```

---

## 2. Labels Assigned by Step 3

### 2.1 FunSuite rule-based class (`funsuite_rule_based_class`)
A string rule over the Step 1 consensus label (`rule_based_class` in `step3_chemical_classifier.py`). It never inspects monomers or SMILES and never echoes an unrecognised class back as a label.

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
Copied from `mibig_top_hit.product_class` (or `class`) of the Step 1 consolidated record. It is only available when Step 3 reads the consolidated report; it is never inferred from the consensus class, so a BGC without a MIBiG hit has `mibig_chemical_class: null`.

### 2.3 NPClassifier natural-product taxonomy (`npclassifier_pathway` / `_superclass` / `_class`)
**NPClassifier** (Kim et al., *J. Nat. Prod.* 2021, 84(11): 2795–2807, [DOI: 10.1021/acs.jnatprod.1c00399](https://doi.org/10.1021/acs.jnatprod.1c00399)) is a deep-neural-network classifier of natural products into the three-level ontology *Pathway → Superclass → Class* plus a glycoside flag. It is served by GNPS2 at [https://npclassifier.gnps2.org](https://npclassifier.gnps2.org) (upstream source [mwang87/NP-Classifier](https://github.com/mwang87/NP-Classifier); the same `docker-compose.yml` self-hosts it after `Classifier/models_folder/models/get_models.sh`, TensorFlow 2.3.0). FunSuite only calls that service (`NPClassifierClient` in `src/funsuite_bgc_np/npclassifier.py`, T38): no fingerprint, model or ontology lives in this repository, so every `npclassifier_*` value was returned by the service.

**Request/answer contract, verified live and against upstream `app.py` on 2026-09-23:**
- `GET {endpoint}/classify?smiles=<url-encoded SMILES>` answers `200` with `{"class_results": [...], "superclass_results": [...], "pathway_results": [...], "isglycoside": bool}` (the [documented GNPS API](https://ccms-ucsd.github.io/GNPSDocumentation/api/)). The Flask view returns `json.dumps(...)` as a plain string, so the `Content-Type` is `text/html; charset=utf-8` even on success; the client checks the status and the body shape, and only records the content type.
- An unparseable SMILES answers `500` with an HTML error page. The same page is served when the service is overloaded, so a `500` (like `429`, a transport error or a non-JSON `200` body) is retried up to `max_retries` attempts with 1 s / 2 s / 4 s (≤ 8 s) back-off, then reported as a failure. Other `4xx` answers and an answer of unexpected shape are not retried. When a SMILES gets no HTTP answer at all (DNS, connection, timeout on every attempt), the endpoint is treated as unreachable for the rest of the run: the remaining uncached SMILES are reported as `not attempted` (`attempts: 0`) instead of each waiting through the timeouts, while cached answers are still served.
- The API exposes no version (the Dash page states "Version - 1.5"; the served models are `NP_classifier_*_V1` from Zenodo record 5068687), so the provenance label carries the date the service answered: `upstream:npclassifier@2026-09-23`. A cache hit keeps the original date.
- GNPS publishes no rate limit and no bulk-query terms (upstream README and GNPS API docs, checked 2026-09-23). The client spaces requests at `requests_per_second` (default 1/s), identifies itself with a `User-Agent`, and sends each SMILES once: every answer is cached under `cache_dir` (default `~/.funsuite/npclassifier/cache`, one JSON file per `(endpoint, SMILES)`, written atomically so concurrent Snakemake jobs can share it). Failures are never cached.

**What the record holds.** The service answers lists (a hybrid compound may belong to two pathways). The schema fields `npclassifier_pathway`, `npclassifier_superclass` and `npclassifier_class` are the `"; "`-joined scalar form (`null` when the list is empty), and `metadata.npclassifier` keeps the verbatim answer: `smiles`, `pathway_results`, `superclass_results`, `class_results`, `isglycoside`, `endpoint`, `retrieved_at`, `from_cache`, `method`. Only `predicted_structure_smiles` is sent; cyclic-variant SMILES are not queried.

**When the fields are `null`.** The BGC has no predicted SMILES (nothing is sent), `--skip-npclassifier` was given (nothing is sent, `metadata.npclassifier_skipped = true`), or the service failed after the bounded retries. In every case `metadata.provenance.npclassifier = not_computed`; a failure is one entry `{stage: "npclassifier", smiles, message, attempts, http_status}` of the report's `metadata.npclassifier_warnings`, logged at WARNING level. No value is ever derived from the consensus class or from another BGC.

**Pre-flight.** `npclassifier` is a `check_tool_health` tool (`required_tools_for_step(3)` = `bgc_mac_map`, `npclassifier`). Nothing is installed locally, so the gate validates the settings only: the endpoint must be an `http(s)` URL with a host and the cache directory (or its nearest existing parent) must be writable; the network is never touched before the run. `funsuite classify` checks the `--npclassifier-*` flags actually given.

### 2.4 Taxonomy slots that are not computed
`classyfire_kingdom`, `classyfire_superclass`, `classyfire_class`, `classyfire_subclass`, `scaffold_family` and `confidence` are `null` in every record and are listed as `not_computed` in `metadata.provenance`. Consumers must read them as "not run", not as "unclassified". No ClassyFire adapter exists yet (T39).

### 2.5 BGC-MAC Attention Ensemble Classification (`BgcMacMapRunner`)
Integrated into Step 3 via `BgcMacMapRunner`, **BGC-MAC** (Biosynthetic Gene Cluster Multi-Attention Classifier; Lu et al., *J. Chem. Inf. Model.* 2026, 66(1): 138–151, [DOI: 10.1021/acs.jcim.5c02082](https://doi.org/10.1021/acs.jcim.5c02082); weights Zenodo [10.5281/zenodo.20688675](https://doi.org/10.5281/zenodo.20688675)) predicts biosynthetic class probabilities across 6 classes (`NRP`, `Other`, `Polyketide`, `RiPP`, `Saccharide`, `Terpene`) from the regional GenBank file. Provenance label: `upstream:bgc-mac@zenodo-20688675`.

**It is the upstream code that runs (T43).** The runner imports the clone `third_party/bgc_annotation` and calls its own functions; FunSuite does not featurise, tokenise or assemble the ensemble itself:
- **Featurisation**: `data_preparation.BGC.Bgc(gbk, database="new").get_enzyme_list()`. A CDS that carries `aSDomain` features contributes its domain translations (one sequence per domain) and a CDS without domains contributes its whole translation. The former FunSuite extractor, which took *all* domains when *any* existed, was deleted. Upstream's parser raises on a CDS without `/translation`; that error is recorded, not hidden.
- **ESM-2 650M embeddings**: `data_preparation.esm2_emb_cal.Esm_BGC` batches (size 32) through the alphabet's batch converter, layer 33, first token; the model is loaded strictly with `esm.pretrained.load_model_and_alphabet_local` (the contact-regression head must sit next to the weights, so `funsuite setup` installs both). The 650M model stays resident across clusters, so the embedding loop of `generate_embedding` is mirrored line by line. Upstream truncates to 1022 tokens only on CUDA; on CPU the whole protein is embedded, and `esm_truncated_to_1022` in the result says which branch ran.
- **Ensemble**: `experiment.ensemble_utils.generate_ensemblelist` (strict `load_state_dict`, one model per fold, kept on the CPU as upstream does) and `predict_MAC` over `MACDataset` / `MAC_collate_fn`; the ensemble-mean sigmoid is the probability vector (four decimals; upstream's CSV rounds to two).
- **Strict assets**: every checkpoint and both ESM-2 files are md5-verified against the Zenodo records before they are read; a mismatch aborts with a `funsuite setup` instruction. There is no `strict=False` and no fallback loader.
- **Ground truth**: `funsuite bgc-mac <gbk> --upstream-cli` runs `experiment/predict_new.py` unchanged as a subprocess (from `<clone>/experiment`, `--ckpt MAC_default`) and parses its `MAC_<stem>_<timestamp>.csv` (columns `NRP, Other, Polyketdie, RiPP, Saccharide, Terpene`, the typo is upstream's). `tests/fixtures/bgc_mac/` holds a real region and the CSVs upstream wrote for it; `tests/test_bgc_mac_map.py` requires the in-process numbers to equal them.
- **No defaults**: a cluster upstream cannot score (no CDS translation), a BGC without a regional GenBank file, a host without the assets, or an upstream error yields `bgc_mac_prediction: null`, `bgc_mac_probabilities: null`, `metadata.provenance.bgc_mac: not_computed`, and one entry in the report's `metadata.bgc_mac_warnings` (`{stage, bgc_id, message}`), logged at WARNING level. The former `Other` / `0.0` placeholder and the debug-level skips are gone.

---

## 3. Deliverables & Output Schema

On every execution, Step 3 exports two primary deliverables directly into `<sample_dir>/classification/`:

### 3.1 JSON Database: `step3_classification.json`
Top-level container conforming to `Step3ClassificationReport`:
```json
{
  "sample_id": "GCA_014839625.1",
  "created_at": "2026-09-16T12:04:12.313000+00:00",
  "total_classified_bgcs": 121,
  "classifications": [
    {
      "bgc_id": "BGC_013_WIWV01000006.1",
      "predicted_structure_smiles": "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C",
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
      "method": "funsuite-heuristic:class-rule",
      "metadata": {
        "source": "Step3ChemicalClassifier",
        "consensus_class": "NRPS",
        "monomer_count": 2,
        "monomers": ["Phe", "Val"],
        "provenance": {
          "classyfire": "not_computed",
          "npclassifier": "upstream:npclassifier@2026-09-23",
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
          "endpoint": "https://npclassifier.gnps2.org",
          "retrieved_at": "2026-09-23T05:57:49.911963+00:00",
          "from_cache": false,
          "method": "upstream:npclassifier@2026-09-23"
        }
      }
    }
  ],
  "classification_tsv_path": ".../classification/chemical_classification.tsv",
  "metadata": {
    "source_file": ".../structures/step2_predictions.json",
    "raichu_structures_classified": 12,
    "bgc_mac_method": "upstream:bgc-mac@zenodo-20688675",
    "bgc_mac_classified": 121,
    "bgc_mac_skipped": false,
    "bgc_mac_warnings": [],
    "npclassifier_endpoint": "https://npclassifier.gnps2.org",
    "npclassifier_skipped": false,
    "npclassifier_unique_smiles": 11,
    "npclassifier_classified": 12,
    "npclassifier_requests_sent": 4,
    "npclassifier_cache_hits": 7,
    "npclassifier_warnings": [
      {"stage": "npclassifier", "smiles": "…", "message": "NPClassifier gave no usable answer after 3 attempt(s): HTTP 500 from NPClassifier, HTML error page (the service could not parse the SMILES or is overloaded)", "attempts": 3, "http_status": 500}
    ]
  }
}
```

The `npclassifier_*` values in the example are illustrative: the real ones are whatever the service returns for that SMILES on that day. `npclassifier_unique_smiles` counts distinct SMILES sent (or that would have been sent), `npclassifier_classified` counts records that received an answer (two BGCs sharing a SMILES both count), and `npclassifier_requests_sent` + `npclassifier_cache_hits` show how many answers came from the network versus the on-disk cache.

### 3.2 Tabular Summary: `chemical_classification.tsv`
Standardized 16-column tab-delimited file. Columns 3-6, 12 and 13 are `N/A` in every row until a ClassyFire adapter exists; columns 7-9 hold the `"; "`-joined NPClassifier answer or `N/A`.
1. `bgc_id`
2. `predicted_structure_smiles`
3. `classyfire_kingdom` (`N/A`)
4. `classyfire_superclass` (`N/A`)
5. `classyfire_class` (`N/A`)
6. `classyfire_subclass` (`N/A`)
7. `npclassifier_pathway` (`"; "`-joined service answer, or `N/A`)
8. `npclassifier_superclass` (idem)
9. `npclassifier_class` (idem)
10. `mibig_chemical_class`
11. `funsuite_rule_based_class`
12. `scaffold_family` (`N/A`)
13. `confidence` (`N/A`)
14. `bgc_mac_prediction`
15. `bgc_mac_probabilities`
16. `method`

---

## 4. Command-Line Execution Reference

**Pre-flight.** Unless `--skip-bgc-mac` is given, `funsuite classify` verifies the BGC-MAC assets (`bgc_mac_map`: the upstream clone, `MAC_default.ckpt`, `MAP_default.ckpt`, `esm2_t33_650M_UR50D.pt` and its `-contact-regression.pt` at their published byte sizes, and the packages) before any work and aborts with a `funsuite setup` instruction if anything is missing; nothing is downloaded at run time, and the runner md5-verifies each file again before loading it. Unless `--skip-npclassifier` is given, it also validates the NPClassifier settings (`npclassifier`: an `http(s)` endpoint URL and a writable cache directory; no network access, see §2.3). The web runner and the Snakemake `classify` pre-flight apply the same gate. The packages are the `ml` and `bgcmac` extras of `pyproject.toml` (`pip install -e ".[ml,bgcmac]"`; `bgcmac` = `rdkit`, `tensorboard`, `pytz`, `gradnorm-pytorch`, what the upstream `experiment/` package imports), which is what `workflow/envs/bgc_mac_map.yaml` installs; the NPClassifier client needs only the standard library.

Step 3 is executed via the unified `funsuite` CLI entry point:

```bash
# Standard invocation on a sample results directory (with automatic BGC-MAC inference):
funsuite classify results/GCA_014839625.1

# With command aliases:
funsuite classify-chemical results/GCA_014839625.1
funsuite step3 results/GCA_014839625.1

# Skip deep-learning BGC-MAC ensemble classification:
funsuite classify results/GCA_014839625.1 --skip-bgc-mac

# Offline host: make no NPClassifier request (npclassifier_* fields stay null, provenance not_computed):
funsuite classify results/GCA_014839625.1 --skip-npclassifier

# NPClassifier settings (defaults: public GNPS2 endpoint, 30 s timeout, 3 attempts, 1 request/s,
# cache ~/.funsuite/npclassifier/cache); e.g. a self-hosted mwang87/NP-Classifier and a shared cache:
funsuite classify results/GCA_014839625.1 \
    --npclassifier-endpoint http://npclassifier.internal:6541 \
    --npclassifier-timeout 60 --npclassifier-retries 5 --npclassifier-rate 4 \
    --npclassifier-cache-dir /shared/funsuite/npclassifier-cache

# Standalone NPClassifier call for one SMILES (verification: aspirin -> pathway "Shikimates and Phenylpropanoids"):
funsuite npclassifier --smiles "CC(=O)Oc1ccccc1C(=O)O"

# Standalone NPClassifier over every unique SMILES of a report (Step 2, Step 1 with structures or Step 3),
# or a text file with one SMILES per line; results and failures in one JSON:
funsuite npclassifier --input results/GCA_014839625.1/structures/step2_predictions.json \
    --output results/GCA_014839625.1/npclassifier/npclassifier_results.json

# Standalone BGC-MAC prediction on any regional GenBank file (in-process, upstream code):
funsuite bgc-mac results/GCA_014839625.1/antismash/WIWV01000021.1.region001.gbk

# Ground truth: upstream's unmodified experiment/predict_new.py as a subprocess, its MAC_*.csv parsed:
funsuite bgc-mac results/GCA_014839625.1/antismash/WIWV01000021.1.region001.gbk --upstream-cli --output mac_upstream.json

# Direct input from Step 2 JSON output:
funsuite classify results/GCA_014839625.1/structures/step2_predictions.json \
    --output results/GCA_014839625.1/classification/step3_classification.json \
    --output-tsv results/GCA_014839625.1/classification/chemical_classification.tsv
```

**Snakemake.** The `step3_chemical_classification` rule forwards the `npclassifier:` section of `config/config.yaml` (`enabled`, `endpoint`, `timeout_s`, `max_retries`, `requests_per_second`, `cache_dir`) to `funsuite classify` as `--npclassifier-*` flags through `BgcMacClassificationStrategy`; `enabled: false` passes `--skip-npclassifier`. The `npclassifier` tool adapter (`workflow/scripts/adapters/npclassifier.py`, registered in `ToolAdapterFactory`) wraps the standalone `funsuite npclassifier --input … --output …` for any SMILES list. The integration config (`.tests/integration/config/config.yaml`) sets `enabled: false` so the test workflow never touches the network.

### Programmatic Python API
```python
from pathlib import Path
from funsuite_bgc_np.npclassifier import NPClassifierClient, NPClassifierConfig
from funsuite_bgc_np.step3_chemical_classifier import Step3ChemicalClassifier

classifier = Step3ChemicalClassifier()
report = classifier.process_sample(
    input_path=Path("results/GCA_014839625.1"),
    # optional: a client with non-default settings (defaults to the public GNPS2 endpoint)
    npclassifier_client=NPClassifierClient(
        NPClassifierConfig(endpoint="http://npclassifier.internal:6541", requests_per_second=4)
    ),
    # skip_npclassifier=True makes no request at all
)

print(f"Total classified BGCs: {report.total_classified_bgcs}")
print(f"NPClassifier: {report.metadata['npclassifier_classified']} classified, "
      f"{len(report.metadata['npclassifier_warnings'])} failed")

# One SMILES, directly:
answer = NPClassifierClient().classify("CC(=O)Oc1ccccc1C(=O)O")
print(answer.pathway_results, answer.method)   # ('Shikimates and Phenylpropanoids',) upstream:npclassifier@<date>
```

