rule predict_bioactivity:
    input:
        "results/annotations/{sample}.gff3"
    output:
        "results/predictions/{sample}.tsv"
    shell:
        """
        mkdir -p results/predictions
        printf 'sample\tactivity_score\tpriority\n' > {output}
        printf '{wildcards.sample}\t0.00\tlow\n' >> {output}
        """
