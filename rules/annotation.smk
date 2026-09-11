rule annotate_bgcs:
    input:
        "results/{sample}/corefinder",
    output:
        "results/{sample}/annotations/{sample}.gff3",
    shell:
        """
        mkdir -p $(dirname {output})
        touch {output}
        """


rule annotate_summary:
    input:
        expand(
            "results/{sample}/annotations/{sample}.gff3",
            sample=glob_wildcards("data/genomes/{sample}.fasta").sample,
        ),
    output:
        "results/summary.tsv",
    shell:
        """
        mkdir -p results
        printf 'sample\tclusters\n' >{output}
        """
