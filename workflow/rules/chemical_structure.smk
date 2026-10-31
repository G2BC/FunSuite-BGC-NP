# ==============================================================================
# Chemical Structure rule (structure routing, RAIChU, BGC-MAP; MASPR and PARAS when asked)
# ==============================================================================


rule chemical_structure:
    input:
        consolidated_json=L("results/{sample}/consolidated/fungi_bgc_consolidated.json"),
    output:
        predictions_json=L(
            "results/{sample}/chemical_structure/chemical_structure.json"
        ),
        predictions_tsv=L(
            "results/{sample}/chemical_structure/stachelhaus_nn_predictions.tsv"
        ),
        # One locus row per BGC and one core row per core enzyme, with the structure route (T235). `funsuite chemical-structure` writes it
        # beside `predictions_json` (no option names it), so the script checks that the two paths agree.
        routes_tsv=L("results/{sample}/chemical_structure/structure_routes.tsv"),
    log:
        "logs/{sample}/structure_prediction.log",
    conda:
        "../envs/raichu.yaml"
    threads: rule_cpus("chemical_structure")
    resources:
        mem_mb=config.get("chemical_structure", {}).get("mem_mb", 12000),
        time_min=config.get("chemical_structure", {}).get("time_min", 60),
    params:
        engine=lambda wildcards: config.get("chemical_structure", {}).get(
            "engine", "ensemble"
        ),
        # `maspr_env` / `maspr_k` / `maspr_flank` reach `funsuite chemical-structure` as --maspr-env /
        # --maspr-k / --maspr-flank when the engine is "maspr" (T37); the MASPR driver runs
        # under `timeouts.chemical_structure` and `maspr_startup_timeout` is refused at parse
        # time (T190).
        # PARAS is on by default (T243, T453): `paras: {enabled: false}` passes --no-paras, else the rule
        # passes --paras --paras-model under any engine; its driver runs in funsuite-paras
        # (FUNSUITE_PARAS_ENV) under `timeouts.chemical_structure`.
        chemical_structure_config=config.get("chemical_structure", {}),
    script:
        "../scripts/run_structure_prediction.py"
