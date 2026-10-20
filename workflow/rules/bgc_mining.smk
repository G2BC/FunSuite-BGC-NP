# ==============================================================================
# BGC Mining rules: fungal BGC identification and consolidation
# ==============================================================================


# The genome-wide InterProScan run (T256, decision 32): once per sample, at the start of BGC
# Mining, over every protein of the genome with the installed member set, GO terms and pathways.
# smips_mining reads it (decision 35: SMIPS runs once, on this run); BGC Annotate ingests it (T268).
# Nextflow and its Java come from the SMIPS environment (smips.yaml, the funsuite-smips env), which
# also holds the funsuite package; the member tools run in the container engine of `funsuite setup`.
rule interproscan:
    input:
        get_genome_input,
    output:
        directory("results/{sample}/interproscan"),
    log:
        "logs/{sample}/interproscan.log",
    conda:
        "../envs/smips.yaml"
    threads: rule_cpus("interproscan")
    resources:
        mem_mb=config.get("interproscan", {}).get("mem_mb", 16000),
        time_min=config.get("interproscan", {}).get("time_min", 10080),
    params:
        tool_name="interproscan",
        extra_config=config.get("interproscan", {}),
    script:
        "../scripts/run_mining_tool.py"


rule antismash_mining:
    input:
        get_genome_input,
    output:
        directory("results/{sample}/antismash"),
    log:
        "logs/{sample}/antismash.log",
    conda:
        "../envs/antismash.yaml"
    threads: rule_cpus("antismash")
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
    threads: rule_cpus("fbgm")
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
    threads: rule_cpus("funbgcex", single_process=True)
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
        antismash=get_antismash_cassis_input,
    output:
        directory("results/{sample}/icsbgc"),
    log:
        "logs/{sample}/icsbgc.log",
    conda:
        "../envs/icsbgc.yaml"
    threads: rule_cpus("icsbgc")
    resources:
        mem_mb=config.get("icsbgc", {}).get("mem_mb", 8000),
        time_min=config.get("icsbgc", {}).get("time_min", 120),
    params:
        tool_name="icsbgc",
        extra_config=config.get("icsbgc", {}),
    script:
        "../scripts/run_mining_tool.py"


rule cassis_mining:
    input:
        get_genome_input,
        smips=get_cassis_smips_input,
        antismash=get_antismash_cassis_input,
    output:
        directory("results/{sample}/cassis"),
    log:
        "logs/{sample}/cassis.log",
    conda:
        "../envs/cassis.yaml"
    threads: rule_cpus("cassis")
    resources:
        mem_mb=config.get("cassis", {}).get("mem_mb", 8000),
        time_min=config.get("cassis", {}).get("time_min", 120),
    params:
        tool_name="cassis",
        extra_config=config.get("cassis", {}),
    script:
        "../scripts/run_mining_tool.py"


# SMIPS reads the genome-wide run of the interproscan rule (an input here) unless smips.interproscan_tsv
# names a TSV computed elsewhere; it never starts InterProScan itself (T256).
rule smips_mining:
    input:
        get_genome_input,
        interproscan=get_smips_interproscan_input,
    output:
        directory("results/{sample}/smips"),
    log:
        "logs/{sample}/smips.log",
    conda:
        "../envs/smips.yaml"
    threads: rule_cpus("smips")
    resources:
        mem_mb=config.get("smips", {}).get("mem_mb", 4000),
        time_min=config.get("smips", {}).get("time_min", 60),
    params:
        tool_name="smips",
        extra_config=get_smips_config,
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
    threads: rule_cpus("starfish")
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
    threads: rule_cpus("corefinder")
    resources:
        mem_mb=config.get("corefinder", {}).get("mem_mb", 12000),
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
    threads: rule_cpus("mibig_blast")
    resources:
        mem_mb=config.get("mibig_blast", {}).get("mem_mb", 8000),
        time_min=config.get("mibig_blast", {}).get("time_min", 60),
    params:
        evalue=config.get("mibig_blast", {}).get("evalue"),
        database_dir=config.get("mibig_blast", {}).get("database_dir", ""),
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
    threads: rule_cpus("bigscape")
    resources:
        mem_mb=config.get("bigscape", {}).get("mem_mb", 8000),
        time_min=config.get("bigscape", {}).get("time_min", 120),
    params:
        cutoff=config.get("bigscape", {}).get("cutoff"),
        classify=config.get("bigscape", {}).get("classify"),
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
    threads: rule_cpus("consolidation")
    resources:
        mem_mb=config.get("consolidation", {}).get("mem_mb", 8000),
        time_min=config.get("consolidation", {}).get("time_min", 60),
    params:
        # `consolidation.strategy`: the Step 1 strategy StrategyFactory resolves (common.smk
        # refuses an unknown name when the workflow is parsed).
        strategy=config.get("consolidation", {}).get("strategy", "consensus"),
        min_overlap_bp=config.get("consolidation", {}).get("min_overlap_bp"),
        min_overlap_fraction=config.get("consolidation", {}).get("min_overlap_fraction"),
        captain_max_distance_bp=config.get("consolidation", {}).get(
            "captain_max_distance_bp"
        ),
        skip_bigscape=config.get("consolidation", {}).get("skip_bigscape", False),
        skip_mibig_blast=config.get("consolidation", {}).get("skip_mibig_blast", False),
        skip_corefinder=config.get("consolidation", {}).get("skip_corefinder", False),
        bigscape_cutoff=config.get("bigscape", {}).get("cutoff"),
        bigscape_classify=config.get("bigscape", {}).get("classify"),
        mibig_evalue=config.get("mibig_blast", {}).get("evalue"),
        mibig_db_dir=config.get("mibig_blast", {}).get("database_dir", ""),
        sample_metadata=get_sample_metadata,
    script:
        "../scripts/run_consolidation.py"
