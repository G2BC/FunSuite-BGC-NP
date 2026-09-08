rule antismash_mining:
    input:
        "data/genomes/{sample}.fasta"
    output:
        directory("results/antismash/{sample}")
    threads: 8
    resources:
        mem_mb=12000,
        time_min=240
    container:
        "docker://antismash/antismash:7.1.0"
    shell:
        """
        mkdir -p {output}
        antismash \
            --taxon fungi \
            --output-dir {output} \
            --genefinding-tool none \
            --cpus {threads} \
            --minimal {input}
        """
