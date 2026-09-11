rule predict_bioactivity:
    input:
        "results/{sample}/annotations/{sample}.gff3",
    output:
        "results/{sample}/predictions/{sample}.tsv",
    shell:
        """
        mkdir -p $(dirname {output})
        printf 'sample\tactivity_score\tpriority\n' >{output}
        printf '{wildcards.sample}\t0.00\tlow\n' >>{output}
        """
