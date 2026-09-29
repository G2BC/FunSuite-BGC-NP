# ==============================================================================
# Step 3: Chemical Classification Rule (BGC-MAC, CHAMOIS, NPClassifier, ClassyFire)
# ==============================================================================


rule step3_chemical_classification:
    input:
        structures="results/{sample}/structures/step2_predictions.json",
        # Read by Step 3 for each BGC's scaffold, span and antiSMASH evidence: they locate the
        # region GenBank BGC-MAC and CHAMOIS read (T102).
        consolidated="results/{sample}/consolidated/fungi_bgc_consolidated.json",
    output:
        classification_json="results/{sample}/classification/step3_classification.json",
        classification_tsv="results/{sample}/classification/chemical_classification.tsv",
    log:
        "logs/{sample}/chemical_classification.log",
    conda:
        "../envs/bgc_mac_map.yaml"
    threads: rule_cpus("step3")
    resources:
        mem_mb=config.get("step3", {}).get("mem_mb", 20000),
        time_min=config.get("step3", {}).get("time_min", 60),
    params:
        method=lambda wildcards: config.get(
            "step3_method", config.get("step3", {}).get("method", "bgc_mac")
        ),
        # NPClassifier REST settings (T38): forwarded as `funsuite classify --npclassifier-*`;
        # `enabled: false` passes --skip-npclassifier.
        npclassifier=lambda wildcards: config.get("npclassifier", {}),
        # ClassyFire REST settings (T39): forwarded as `funsuite classify --classyfire-*`;
        # `enabled: false` passes --skip-classyfire.
        classyfire=lambda wildcards: config.get("classyfire", {}),
        # CHAMOIS settings (T51): opt-in (T101). `step3.chamois.enabled: true` passes
        # `funsuite classify --chamois`; otherwise no flag is passed and CHAMOIS does not run.
        chamois=lambda wildcards: config.get("step3", {}).get("chamois", {}),
    script:
        "../scripts/run_chemical_classification.py"
