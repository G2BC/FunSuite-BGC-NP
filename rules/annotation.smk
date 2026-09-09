rule annotate_bgcs:
    input:
        "results/corefinder/{sample}",
    output:
        "results/annotations/{sample}.gff3",
    shell:
        """
        mkdir -p results/annotations
        touch {output}
        """


rule annotate_summary:
    input:
        expand(
            "results/annotations/{sample}.gff3",
            sample=glob_wildcards("data/genomes/{sample}.fasta").sample,
        ),
    output:
        "results/annotations/summary.tsv",
    shell:
        """
        mkdir -p results/annotations
        printf 'sample\tclusters\n' >{output}
        """
