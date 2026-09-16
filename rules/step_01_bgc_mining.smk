rule antismash_mining:
    input:
        "data/genomes/{sample}",
    output:
        directory("results/{sample}/antismash"),
    conda:
        "../envs/antismash.yaml"
    threads: 8
    resources:
        mem_mb=12000,
        time_min=240,
    params:
        annotation_profile=lambda wildcards: config.get("antismash_annotation_profile", "comprehensive"),
        extra_args=lambda wildcards: config.get("antismash_extra_args", ""),
    shell:
        """
        set -euo pipefail
        EXTRA_ARG=""
        if [ -n "{params.extra_args}" ]; then EXTRA_ARG="{params.extra_args}"; fi
        funsuite antismash "{input}" --output-dir results --cpus {threads} --annotation-profile {params.annotation_profile} $EXTRA_ARG
        """


rule fbgm_mining:
    input:
        "data/genomes/{sample}",
    output:
        directory("results/{sample}/fbgm"),
    conda:
        "../envs/fbgm.yaml"
    threads: 4
    resources:
        mem_mb=8000,
        time_min=120,
    params:
        fbgm_script=lambda wildcards: config.get("fbgm_script", ""),
        pred_score_top_ratio=lambda wildcards: config.get("fbgm_pred_score_top_ratio", 0.01),
        n_submodel=lambda wildcards: config.get("fbgm_n_submodel", 16),
    shell:
        """
        set -euo pipefail
        SCRIPT_ARG=""
        if [ -n "{params.fbgm_script}" ]; then SCRIPT_ARG="--fbgm-script {params.fbgm_script}"; fi
        funsuite fbgm "{input}" --output-dir results --pred-score-top-ratio {params.pred_score_top_ratio} --n-submodel {params.n_submodel} $SCRIPT_ARG
        """


rule funbgcex_mining:
    input:
        "data/genomes/{sample}",
    output:
        directory("results/{sample}/funbgcex"),
    conda:
        "../envs/funbgcex.yaml"
    threads: 2
    resources:
        mem_mb=8000,
        time_min=120,
    params:
        funbgcex_script=lambda wildcards: config.get("funbgcex_script", ""),
        mode=lambda wildcards: config.get("funbgcex_mode", "all"),
    shell:
        """
        set -euo pipefail
        SCRIPT_ARG=""
        if [ -n "{params.funbgcex_script}" ]; then SCRIPT_ARG="--funbgcex-script {params.funbgcex_script}"; fi
        funsuite funbgcex "{input}" --output-dir results -m {params.mode} $SCRIPT_ARG
        """


rule icsbgc_mining:
    input:
        "data/genomes/{sample}",
    output:
        directory("results/{sample}/icsbgc"),
    conda:
        "../envs/icsbgc.yaml"
    threads: 2
    resources:
        mem_mb=8000,
        time_min=120,
    params:
        evalue=lambda wildcards: config.get("icsbgc_evalue", 1e-4),
    shell:
        """
        set -euo pipefail
        funsuite icsbgc "{input}" --output-dir results --evalue {params.evalue}
        """


rule toucan_mining:
    input:
        "data/genomes/{sample}",
    output:
        directory("results/{sample}/toucan"),
    conda:
        "../envs/toucan.yaml"
    threads: 4
    resources:
        mem_mb=8000,
        time_min=120,
    params:
        classifier=lambda wildcards: config.get("toucan_classifier", "randomforest"),
        threshold=lambda wildcards: config.get("toucan_threshold", 0.50),
        window_length=lambda wildcards: config.get("toucan_window_length", 7000),
        overlap=lambda wildcards: config.get("toucan_overlap", 0.50),
        successive=lambda wildcards: config.get("toucan_successive", 1),
        min_genes=lambda wildcards: config.get("toucan_min_genes", 2),
    shell:
        """
        set -euo pipefail
        funsuite toucan "{input}" --output-dir results \
            --classifier {params.classifier} \
            --threshold {params.threshold} \
            --window-length {params.window_length} \
            --overlap {params.overlap} \
            --successive {params.successive} \
            --min-genes {params.min_genes}
        """


rule cassis_mining:
    input:
        "data/genomes/{sample}",
    output:
        directory("results/{sample}/cassis"),
    conda:
        "../envs/cassis.yaml"
    threads: 2
    resources:
        mem_mb=8000,
        time_min=120,
    params:
        gap_length=lambda wildcards: config.get("cassis_gap_length", 2),
        max_frequency=lambda wildcards: config.get("cassis_max_frequency", 0.01),
        evalue=lambda wildcards: config.get("cassis_evalue", 1e-4),
    shell:
        """
        set -euo pipefail
        funsuite cassis "{input}" --output-dir results \
            --gap-length {params.gap_length} \
            --max-frequency {params.max_frequency} \
            --evalue {params.evalue}
        """


rule smips_mining:
    input:
        "data/genomes/{sample}",
    output:
        directory("results/{sample}/smips"),
    conda:
        "../envs/cassis.yaml"
    threads: 2
    resources:
        mem_mb=4000,
        time_min=60,
    params:
        evalue=lambda wildcards: config.get("smips_evalue", 1e-4),
    shell:
        """
        set -euo pipefail
        funsuite smips "{input}" --output-dir results --evalue {params.evalue}
        """


rule starfish_mining:
    input:
        "data/genomes/{sample}",
    output:
        directory("results/{sample}/starfish"),
    conda:
        "../envs/starfish.yaml"
    threads: 4
    resources:
        mem_mb=8000,
        time_min=120,
    params:
        evalue=lambda wildcards: config.get("starfish_evalue", 1e-4),
        window_size=lambda wildcards: config.get("starfish_window_size", 100000),
        min_dr=lambda wildcards: config.get("starfish_min_dr", 4),
        max_dr=lambda wildcards: config.get("starfish_max_dr", 40),
    shell:
        """
        set -euo pipefail
        funsuite starfish "{input}" --output-dir results \
            --evalue {params.evalue} \
            --window-size {params.window_size} \
            --min-dr {params.min_dr} \
            --max-dr {params.max_dr} \
            --cpus {threads}
        """


rule corefinder_annotation:
    input:
        "results/{sample}",
    output:
        directory("results/{sample}/corefinder"),
    conda:
        "../envs/corefinder.yaml"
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
        funsuite corefinder "{input}" --output-dir results $SCRIPT_ARG $MODEL_ARG
        """


rule mibig_blast:
    input:
        "results/{sample}",
    output:
        directory("results/{sample}/mibig_blast"),
    threads: 4
    resources:
        mem_mb=8000,
        time_min=60,
    params:
        evalue=lambda wildcards: config.get("mibig_evalue", 1e-5),
    shell:
        """
        set -euo pipefail
        funsuite mibig-blast "{input}" --output-dir "{output}" --cpus {threads} --evalue {params.evalue}
        """


rule bigscape_clustering:
    input:
        "results/{sample}",
    output:
        directory("results/{sample}/bigscape"),
    conda:
        "../envs/bigscape.yaml"
    threads: 4
    resources:
        mem_mb=8000,
        time_min=120,
    params:
        cutoff=lambda wildcards: config.get("bigscape_cutoff", 0.30),
    shell:
        """
        set -euo pipefail
        funsuite bigscape "{input}" --output-dir "{output}" --cpus {threads} --cutoff {params.cutoff}
        """


rule bgc_consolidation:
    input:
        "results/{sample}",
    output:
        "results/{sample}/consolidated/fungi_bgc_consolidated.json",
    params:
        min_overlap_bp=lambda wildcards: config.get("min_overlap_bp", 1),
        min_overlap_fraction=lambda wildcards: config.get("min_overlap_fraction", 0.0),
        skip_bigscape=lambda wildcards: "--skip-bigscape" if config.get("skip_bigscape", False) else "",
        skip_mibig_blast=lambda wildcards: "--skip-mibig-blast" if config.get("skip_mibig_blast", False) else "",
        skip_corefinder=lambda wildcards: "--skip-corefinder" if config.get("skip_corefinder", False) else "",
    shell:
        """
        set -euo pipefail
        funsuite consolidate "{input}" \
            --min-overlap-bp {params.min_overlap_bp} \
            --min-overlap-fraction {params.min_overlap_fraction} \
            {params.skip_bigscape} \
            {params.skip_mibig_blast} \
            {params.skip_corefinder}
        """

