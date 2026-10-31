# ==============================================================================
# Curated join rule (T602, board decision 68 D-C1/D-C2): the structure of record of each BGC
# ==============================================================================
# The one rule with an edge from BOTH `chemical_structure` and `bgc_annotate` (the user's decision of 2026-10-31, "join after
# both"): the two stay independent in the DAG and run side by side (decision 30), and this job runs when both have ended. It
# reads their two reports and writes `chemical_structure/structure_of_record.json` (the structure of record of each BGC: the
# curated compound set of an S1 match, the reference compound of an S2 match as an analogue, else the prediction), the curated
# structures and substrates, and the benchmark `chemical_structure/curated_vs_predicted.tsv`. Chemical Structure's own report is
# only read, never rewritten, so its job does not run again. T617 (the user's decision of 2026-10-31, "in the curated join"): where a BGC's curated
# A-domain architecture matched, the join also starts ONE subprocess of the `funsuite-raichu` environment (`FUNSUITE_RAICHU_ENV`, which the
# `onstart` gate already verifies for `chemical_structure`) that re-assembles the structure with MIBiG's substrates as a ranked alternative. `chemical_classification` takes the join as an input, so
# Chemical Classification and Bioactivity & Properties wait for BGC Annotate too and never send the predicted scaffold of a
# curated BGC to an external service (ClassyFire, Deep-PK). Nothing is downloaded (RAIChU runs in its own environment, only for a due BGC): two JSON reports are read in
# one process of the root environment (RDKit measures the benchmark), so the rule declares no `threads:` and no config section.


rule curated_join:
    input:
        structures=L("results/{sample}/chemical_structure/chemical_structure.json"),
        annotation=L("results/{sample}/bgc_annotate/bgc_annotate.json"),
    output:
        join_json=L("results/{sample}/chemical_structure/structure_of_record.json"),
        benchmark_tsv=L("results/{sample}/chemical_structure/curated_vs_predicted.tsv"),
    log:
        "logs/{sample}/curated_join.log",
    conda:
        "funsuite-bgc-np"
    resources:
        mem_mb=2000,
        time_min=30,
    script:
        "../scripts/run_curated_join.py"
