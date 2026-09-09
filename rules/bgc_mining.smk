rule antismash_mining:
    input:
        directory("data/genomes/{sample}"),
    output:
        directory("results/antismash/{sample}"),
    threads: 8
    resources:
        mem_mb=12000,
        time_min=240,
    shell:
        """
        set -euo pipefail
        funsuite mine "{input}" --output-dir results/antismash --cpus {threads} --skip-corefinder
        """


rule corefinder_annotation:
    input:
        directory("results/antismash/{sample}"),
    output:
        directory("results/corefinder/{sample}"),
    params:
        corefinder_script=lambda wildcards: config.get("corefinder_script", ""),
        model_dir=lambda wildcards: config.get("corefinder_model_dir", ""),
    shell:
        """
        set -euo pipefail
        SCRIPT_ARG=""
        MODEL_ARG=""
        if [ -n "{params.corefinder_script}" ]; then SCRIPT_ARG="--corefinder-script {params.corefinder_script}"; fi
        if [ -n "{params.model_dir}" ]; then MODEL_ARG="--model-dir {params.model_dir}"; fi
        funsuite corefinder "{input}" --output-dir "{output}" $SCRIPT_ARG $MODEL_ARG
        """
