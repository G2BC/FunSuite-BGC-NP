# ==============================================================================
# Step 2: Chemical Structure Prediction Rule
# ==============================================================================


rule step2_structure_prediction:
    input:
        consolidated_json="results/{sample}/consolidated/fungi_bgc_consolidated.json",
    output:
        predictions_json="results/{sample}/structures/step2_predictions.json",
        predictions_tsv="results/{sample}/structures/stachelhaus_nn_predictions.tsv",
    log:
        "logs/{sample}/structure_prediction.log",
    conda:
        "../envs/raichu.yaml"
    threads: config.get("step2", {}).get("threads", 4)
    resources:
        mem_mb=config.get("step2", {}).get("mem_mb", 8000),
        time_min=config.get("step2", {}).get("time_min", 60),
    params:
        engine=lambda wildcards: config.get(
            "step2_engine", config.get("step2", {}).get("engine", "ensemble")
        ),
        # `maspr_env` / `maspr_k` / `maspr_startup_timeout` reach `funsuite structure` as
        # --maspr-env / --maspr-k / --maspr-startup-timeout when the engine is "maspr" (T37).
        step2_config=config.get("step2", {}),
    script:
        "../scripts/run_structure_prediction.py"
