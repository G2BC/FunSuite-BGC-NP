from pathlib import Path


include: "rules/common.smk"
include: "rules/bgc_mining.smk"
include: "rules/annotation.smk"
include: "rules/prediction.smk"


GENOMES = sorted(set(glob_wildcards("data/genomes/{sample}/{genome_file}").sample))


rule all:
    input:
        expand("results/antismash/{sample}", sample=GENOMES) if GENOMES else [],
        expand("results/corefinder/{sample}", sample=GENOMES) if GENOMES else [],
        expand("results/annotations/{sample}.gff3", sample=GENOMES) if GENOMES else [],
        expand("results/predictions/{sample}.tsv", sample=GENOMES) if GENOMES else [],


onstart:
    shell("mkdir -p results logs tmp")
