# ==============================================================================
# Gene Prediction rule (T552, board decision 65): opt-in, one small genomic sequence per sample
# ==============================================================================
# `gene_prediction.enabled: true` puts this rule before BGC Mining: the sample's input (the sheet's `path`: a folder holding one
# GenBank or FASTA file, or that file) is the rule's input, and its output directory `results/<sample>/gene_prediction/` is what every BGC
# Mining tool reads (`get_mining_input` of common.smk: the tools take a genome FOLDER, and this one holds the annotated GenBank
# `<sample>.gbk` and no other sequence file) and what the consolidation reads its assembly from (`--from-gene-prediction`: the GenBank by
# name, which records `metadata.input_from_step` and refuses a stale output). With `enabled: false` (the default) the rule is never a
# dependency and a run plans exactly the jobs it planned before Gene Prediction existed.
#
# The job runs `funsuite gene-prediction --strategy <gene_prediction.strategy> --sample-id <sample>` (the command runs the input guard,
# each predictor as its own process in its helper environment, the intact-model gate, the locus tags and writes the files), so the
# predictors are reached through their `FUNSUITE_<TOOL>_ENV` variables, as the BGC Annotate annotators are, and the onstart gate
# verifies them first (`required_tools_for_step("gene_prediction", strategy=...)`). The output is the directory (like a mining tool's):
# the GenBank, the GFF3, the proteins, the report `gene_prediction.json`, the rejected models and each predictor's own files (`raw/`,
# `candidates/`). Snakemake empties it before the job and removes it when the job fails: the reason of a failed Gene Prediction is in
# `logs/<sample>/gene_prediction.log`.
#
# Network: none in the single-predictor strategies. The strategies that arrive with T564 fetch the host's models from NCBI at run time
# (the board-rule exception of 2026-10-29) unless `offline` is set; those keys come with the code that reads them.


rule gene_prediction:
    input:
        sequence=get_genome_input,
    output:
        directory(L("results/{sample}/gene_prediction")),
    log:
        "logs/{sample}/gene_prediction.log",
    conda:
        "funsuite-bgc-np"
    threads: rule_cpus("gene_prediction")
    resources:
        # Gene Prediction needs 16 GB or more (the predictors run one after the other; Vipsania peaked at 13.9 GB in benchmark v1, T543).
        mem_mb=config.get("gene_prediction", {}).get("mem_mb", 16000),
        time_min=config.get("gene_prediction", {}).get("time_min", 1440),
    params:
        # `gene_prediction.strategy`: the strategy StrategyFactory resolves (common.smk refuses an unknown name when the workflow is
        # parsed; the default is `combined`, T559).
        strategy=config.get("gene_prediction", {}).get("strategy", "combined"),
        # Unset: not forwarded, so `funsuite gene-prediction` applies TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"] and the report
        # records the limit it used.
        max_sequence_bp=config.get("gene_prediction", {}).get("max_sequence_bp"),
        # starfish's six gene families and the captain calls on Gene Prediction's genes always run with Gene Prediction (T569, always on since T628, board decision 72: `gene_prediction.starfish`
        # is implied by `enabled`; `--starfish` is accepted and does nothing); BGC Mining then skips starfish (`starfish_mining` is not planned) and the consolidation reads this run.
        starfish=GENE_PREDICTION_STARFISH,
    script:
        "../scripts/run_gene_prediction.py"
