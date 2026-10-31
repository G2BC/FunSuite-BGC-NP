# ==============================================================================
# Bioactivity & Properties rule (PIKAChU, ADMET-AI; Deep-PK when asked)
# ==============================================================================


rule bioactivity_properties:
    input:
        structures=L("results/{sample}/chemical_structure/chemical_structure.json"),
        classification=L(
            "results/{sample}/chemical_classification/chemical_classification.json"
        ),
    output:
        bioactivity_json=L(
            "results/{sample}/bioactivity_properties/bioactivity_properties.json"
        ),
        bioactivity_tsv=L(
            "results/{sample}/bioactivity_properties/bioactivity_predictions.tsv"
        ),
    log:
        "logs/{sample}/bioactivity_prediction.log",
    conda:
        "../envs/admet_ai.yaml"
    threads: rule_cpus("bioactivity_properties")
    resources:
        mem_mb=config.get("bioactivity_properties", {}).get("mem_mb", 8000),
        time_min=config.get("bioactivity_properties", {}).get("time_min", 60),
    params:
        model=lambda wildcards: config.get("bioactivity_properties", {}).get(
            "model", "ensemble"
        ),
        # ADMET-AI settings (T40): forwarded to `funsuite bioactivity-properties`; `enabled: false`
        # passes --skip-admet-ai (only the PIKAChU molecular weight is computed).
        admet_ai=lambda wildcards: config.get("bioactivity_properties", {}).get(
            "admet_ai", {}
        ),
        # Deep-PK REST settings (T91): opt-in (T95). `enabled: true` passes `funsuite
        # bioactivity --deeppk` and the `--deeppk-*` options; otherwise no flag is passed and no
        # SMILES is sent to the service.
        deeppk=lambda wildcards: config.get("deeppk", {}),
    script:
        "../scripts/run_bioactivity_prediction.py"
