# ==============================================================================
# Final output rule (T620, T612 part c): the deliverables of a sample, built once from the merged dataset
# ==============================================================================
# `funsuite export` reads `results/<sample>/merged/fungi_bgc_merged.json` (and the Gene Prediction report, BGC Mining's GenBank and the join
# when the tree holds them) and writes `results/<sample>/h_final_output/`: `<sample>.json`, `.gbk`, `.gff3`, the summary TSVs, README.txt and
# manifest.tsv. It runs no tool and downloads nothing, so the onstart gate has nothing for it and it needs no config section.


rule final_output:
    input:
        merged_json=L("results/{sample}/merged/fungi_bgc_merged.json"),
    output:
        final_json=L("results/{sample}/h_final_output/{sample}.json"),
    log:
        "logs/{sample}/final_output.log",
    conda:
        "funsuite-bgc-np"
    resources:
        mem_mb=2000,
        time_min=30,
    script:
        "../scripts/run_final_output.py"
