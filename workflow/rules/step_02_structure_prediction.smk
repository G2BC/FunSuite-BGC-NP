# ==============================================================================
# Step 2: Chemical Structure Prediction Rule
# ==============================================================================


rule step2_structure_prediction:
    input:
        consolidated_json="results/{sample}/consolidated/fungi_bgc_consolidated.json",
    output:
        predictions_json="results/{sample}/structures/step2_predictions.json",
        predictions_tsv="results/{sample}/structures/stachelhaus_nn_predictions.tsv",
        # One locus row per BGC and one core row per core enzyme, with the structure route (T235). `funsuite structure` writes it
        # beside `predictions_json` (no option names it), so the script checks that the two paths agree.
        routes_tsv="results/{sample}/structures/structure_routes.tsv",
    log:
        "logs/{sample}/structure_prediction.log",
    conda:
        "../envs/raichu.yaml"
    threads: rule_cpus("step2")
    resources:
        mem_mb=config.get("step2", {}).get("mem_mb", 12000),
        time_min=config.get("step2", {}).get("time_min", 60),
    params:
        engine=lambda wildcards: config.get(
            "step2_engine", config.get("step2", {}).get("engine", "ensemble")
        ),
        # `maspr_env` / `maspr_k` / `maspr_flank` reach `funsuite structure` as --maspr-env /
        # --maspr-k / --maspr-flank when the engine is "maspr" (T37); the MASPR driver runs
        # under `timeouts.step2` and `maspr_startup_timeout` is refused at parse time (T190).
        # `paras: {enabled: true, model: ...}` adds --paras --paras-model under any engine (T243,
        # opt-in); its driver runs in funsuite-paras (FUNSUITE_PARAS_ENV) under `timeouts.step2`.
        step2_config=config.get("step2", {}),
    script:
        "../scripts/run_structure_prediction.py"
