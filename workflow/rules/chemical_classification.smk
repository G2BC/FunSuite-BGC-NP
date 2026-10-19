# ==============================================================================
# Chemical Classification rule (BGC-MAC, CHAMOIS, NP-Classifier, ClassyFire)
# ==============================================================================


rule chemical_classification:
    input:
        structures="results/{sample}/chemical_structure/chemical_structure.json",
        # Read by Step 3 for each BGC's scaffold, span and antiSMASH evidence: they locate the
        # region GenBank BGC-MAC and CHAMOIS read (T102).
        consolidated="results/{sample}/consolidated/fungi_bgc_consolidated.json",
    output:
        classification_json="results/{sample}/chemical_classification/chemical_classification.json",
        classification_tsv="results/{sample}/chemical_classification/chemical_classification.tsv",
    log:
        "logs/{sample}/chemical_classification.log",
    conda:
        "../envs/bgc_mac_map.yaml"
    threads: rule_cpus("chemical_classification")
    resources:
        mem_mb=config.get("chemical_classification", {}).get("mem_mb", 20000),
        time_min=config.get("chemical_classification", {}).get("time_min", 60),
    params:
        method=lambda wildcards: config.get("chemical_classification", {}).get(
            "method", "bgc_mac"
        ),
        # NP-Classifier (T191): runs locally (the funsuite-npclassifier env through
        # FUNSUITE_NPCLASSIFIER_ENV); its only setting is `enabled`, and `enabled: false` passes
        # --skip-npclassifier. The REST keys of earlier versions are refused at parse time.
        npclassifier=lambda wildcards: config.get("npclassifier", {}),
        # ClassyFire REST settings (T39): forwarded as `funsuite chemical-classification --classyfire-*`;
        # `enabled: false` passes --skip-classyfire.
        classyfire=lambda wildcards: config.get("classyfire", {}),
        # CHAMOIS settings (T51): opt-in (T101). `chemical_classification.chamois.enabled: true`
        # passes `funsuite chemical-classification --chamois`; otherwise no flag is passed and CHAMOIS does not
        # run.
        chamois=lambda wildcards: config.get("chemical_classification", {}).get(
            "chamois", {}
        ),
    script:
        "../scripts/run_chemical_classification.py"
