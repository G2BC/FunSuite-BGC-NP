# NP-Classifier fixture (T191)

`gnps2_service_answers_2026-10-06.json`: what the public GNPS2 deployment
(`https://npclassifier.gnps2.org/classify?smiles=<SMILES>`) answered for 71 SMILES on 2026-10-06.

- **How it was recorded:** the REST client of `origin/main` `5f18d65` (`funsuite_bgc_np/npclassifier.py`
  before T191), one request per second, `max_retries` 2, through `run_npclassifier` over a text file
  of the SMILES. Each entry keeps upstream's own four fields (`pathway_results`, `superclass_results`,
  `class_results`, `isglycoside`) and the SMILES; the client's bookkeeping (`endpoint`, `retrieved_at`,
  `method`) is left out. A SMILES with a wildcard atom was never sent (T113), so none is here.
- **The SMILES:** 68 natural products and simple compounds written for the comparison (penicillin G,
  caffeine, morphine, quercetin, lovastatin, artemisinin, erythromycin, cholesterol, carotene, glycosides,
  peptides, fatty acids, terpenes, alkaloids, flavonoids, ...) and the three whole structures of the demo
  report of `NC_007199.1`.
- **What reads it:** `tests/test_npclassifier_real.py` (integration tier) asks the local models of
  `funsuite-npclassifier` the same questions and requires the same four fields for each: 71 of 71
  identical on 2026-10-06 with RDKit 2021.03.5 and TensorFlow 2.10. The same file asked with RDKit
  2024.03.6 and TensorFlow 2.15 gave 0 of 71 (`docs/step_03_chemical_classification.md` section 2.3b).
- **Licence:** the data of NP-Classifier are CC0 (upstream README); the SMILES are public structures.
