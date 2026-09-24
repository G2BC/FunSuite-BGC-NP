# ==============================================================================
# Step 1: Fungal BGC Identification, Annotation, and Consolidation Rules
# ==============================================================================


rule antismash_mining:
    input:
        get_genome_input,
    output:
        directory("results/{sample}/antismash"),
    log:
        "logs/{sample}/antismash.log",
    conda:
        "../envs/antismash.yaml"
    threads: config.get("antismash", {}).get("threads", 8)
    resources:
        mem_mb=config.get("antismash", {}).get("mem_mb", 12000),
        time_min=config.get("antismash", {}).get("time_min", 240),
    params:
        tool_name="antismash",
        extra_config=config.get("antismash", {}),
    script:
        "../scripts/run_mining_tool.py"


rule fbgm_mining:
    input:
        get_genome_input,
    output:
        directory("results/{sample}/fbgm"),
    log:
        "logs/{sample}/fbgm.log",
    conda:
        "../envs/fbgm.yaml"
    threads: config.get("fbgm", {}).get("threads", 4)
    resources:
        mem_mb=config.get("fbgm", {}).get("mem_mb", 8000),
        time_min=config.get("fbgm", {}).get("time_min", 120),
    params:
        tool_name="fbgm",
        extra_config=config.get("fbgm", {}),
    script:
        "../scripts/run_mining_tool.py"


rule funbgcex_mining:
    input:
        get_genome_input,
    output:
        directory("results/{sample}/funbgcex"),
    log:
        "logs/{sample}/funbgcex.log",
    conda:
        "../envs/funbgcex.yaml"
    threads: config.get("funbgcex", {}).get("threads", 2)
    resources:
        mem_mb=config.get("funbgcex", {}).get("mem_mb", 8000),
        time_min=config.get("funbgcex", {}).get("time_min", 120),
    params:
        tool_name="funbgcex",
        extra_config=config.get("funbgcex", {}),
    script:
        "../scripts/run_mining_tool.py"


rule icsbgc_mining:
    input:
        get_genome_input,
    output:
        directory("results/{sample}/icsbgc"),
    log:
        "logs/{sample}/icsbgc.log",
    conda:
        "../envs/icsbgc.yaml"
    container:
        get_container("icsbgc")
    threads: config.get("icsbgc", {}).get("threads", 2)
    resources:
        mem_mb=config.get("icsbgc", {}).get("mem_mb", 8000),
        time_min=config.get("icsbgc", {}).get("time_min", 120),
    params:
        tool_name="icsbgc",
        extra_config=config.get("icsbgc", {}),
    script:
        "../scripts/run_mining_tool.py"


rule toucan_mining:
    input:
        get_genome_input,
    output:
        directory("results/{sample}/toucan"),
    log:
        "logs/{sample}/toucan.log",
    conda:
        "../envs/toucan.yaml"
    threads: config.get("toucan", {}).get("threads", 4)
    resources:
        mem_mb=config.get("toucan", {}).get("mem_mb", 8000),
        time_min=config.get("toucan", {}).get("time_min", 120),
    params:
        tool_name="toucan",
        extra_config=config.get("toucan", {}),
    script:
        "../scripts/run_mining_tool.py"


rule cassis_mining:
    input:
        get_genome_input,
    output:
        directory("results/{sample}/cassis"),
    log:
        "logs/{sample}/cassis.log",
    conda:
        "../envs/cassis.yaml"
    container:
        get_container("cassis")
    threads: config.get("cassis", {}).get("threads", 2)
    resources:
        mem_mb=config.get("cassis", {}).get("mem_mb", 8000),
        time_min=config.get("cassis", {}).get("time_min", 120),
    params:
        tool_name="cassis",
        extra_config=config.get("cassis", {}),
    script:
        "../scripts/run_mining_tool.py"


rule smips_mining:
    input:
        get_genome_input,
    output:
        directory("results/{sample}/smips"),
    log:
        "logs/{sample}/smips.log",
    conda:
        "../envs/smips.yaml"
    container:
        get_container("smips")
    threads: config.get("smips", {}).get("threads", 2)
    resources:
        mem_mb=config.get("smips", {}).get("mem_mb", 4000),
        time_min=config.get("smips", {}).get("time_min", 60),
    params:
        tool_name="smips",
        extra_config=config.get("smips", {}),
    script:
        "../scripts/run_mining_tool.py"


rule starfish_mining:
    input:
        get_genome_input,
    output:
        directory("results/{sample}/starfish"),
    log:
        "logs/{sample}/starfish.log",
    conda:
        "../envs/starfish.yaml"
    container:
        get_container("starfish")
    threads: config.get("starfish", {}).get("threads", 4)
    resources:
        mem_mb=config.get("starfish", {}).get("mem_mb", 8000),
        time_min=config.get("starfish", {}).get("time_min", 120),
    params:
        tool_name="starfish",
        extra_config=config.get("starfish", {}),
    script:
        "../scripts/run_mining_tool.py"


rule corefinder_annotation:
    input:
        get_primary_mining_dirs,
    output:
        directory("results/{sample}/corefinder"),
    log:
        "logs/{sample}/corefinder.log",
    conda:
        "../envs/corefinder.yaml"
    threads: config.get("corefinder", {}).get("threads", 1)
    resources:
        mem_mb=config.get("corefinder", {}).get("mem_mb", 8000),
        time_min=config.get("corefinder", {}).get("time_min", 60),
    params:
        tool_name="corefinder",
        extra_config=config.get("corefinder", {}),
    script:
        "../scripts/run_mining_tool.py"


rule mibig_blast:
    input:
        get_primary_mining_dirs,
    output:
        directory("results/{sample}/mibig_blast"),
    log:
        "logs/{sample}/mibig_blast.log",
    conda:
        "../envs/mibig_blast.yaml"
    threads: config.get("mibig_blast", {}).get("threads", 4)
    resources:
        mem_mb=config.get("mibig_blast", {}).get("mem_mb", 8000),
        time_min=config.get("mibig_blast", {}).get("time_min", 60),
    params:
        evalue=config.get("mibig_blast", {}).get("evalue", 1.0e-5),
    script:
        "../scripts/run_mibig_blast.py"


rule bigscape_clustering:
    input:
        get_primary_mining_dirs,
    output:
        directory("results/{sample}/bigscape"),
    log:
        "logs/{sample}/bigscape.log",
    conda:
        "../envs/bigscape.yaml"
    threads: config.get("bigscape", {}).get("threads", 4)
    resources:
        mem_mb=config.get("bigscape", {}).get("mem_mb", 8000),
        time_min=config.get("bigscape", {}).get("time_min", 120),
    params:
        cutoff=config.get("bigscape", {}).get("cutoff", 0.30),
        classify=config.get("bigscape", {}).get("classify", "category"),
    script:
        "../scripts/run_bigscape.py"


rule bgc_consolidation:
    input:
        get_sample_mining_dirs,
    output:
        "results/{sample}/consolidated/fungi_bgc_consolidated.json",
    log:
        "logs/{sample}/consolidation.log",
    conda:
        "funsuite-bgc-np"
    threads: config.get("consolidation", {}).get("threads", 1)
    resources:
        mem_mb=config.get("consolidation", {}).get("mem_mb", 8000),
        time_min=config.get("consolidation", {}).get("time_min", 60),
    params:
        min_overlap_bp=config.get("consolidation", {}).get("min_overlap_bp", 1),
        min_overlap_fraction=config.get("consolidation", {}).get(
            "min_overlap_fraction", 0.0
        ),
        starship_cutoff=config.get("consolidation", {}).get("starship_cutoff", 50000),
        skip_bigscape=config.get("consolidation", {}).get("skip_bigscape", False),
        skip_mibig_blast=config.get("consolidation", {}).get("skip_mibig_blast", False),
        skip_corefinder=config.get("consolidation", {}).get("skip_corefinder", False),
        sample_metadata=get_sample_metadata,
    script:
        "../scripts/run_consolidation.py"
