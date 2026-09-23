#!/bin/sh
# Snakemake runs this after creating workflow/envs/cassis.yaml (env activated); after a
# manual `conda env create -f workflow/envs/cassis.yaml`, run it once yourself:
#   conda run -n funsuite-cassis sh workflow/envs/cassis.post-deploy.sh
# cassis.pl / cassis_meme.pl import four Perl modules that have no conda package on
# conda-forge or bioconda (checked 2026-09-23): List::AllUtils, Roman, Sys::CpuAffinity and
# Text::Autoformat. They are installed from CPAN here with the environment's own perl and
# cpanm, pinned to the releases current on 2026-09-23 (Sys::CpuAffinity is XS, hence the
# compiler in the env file). Environment-creation time only, never at run time;
# `funsuite setup --check-only` verifies afterwards that every module loads.
set -eu
cpanm --notest \
    List::AllUtils@0.19 \
    Roman@1.24 \
    Sys::CpuAffinity@1.12 \
    Text::Autoformat@1.75
perl -e 'for my $m (@ARGV) { eval "require $m; 1" or die "cassis.post-deploy.sh: $m did not install\n" }' \
    List::AllUtils Roman Sys::CpuAffinity Text::Autoformat \
    Bio::SeqIO XML::LibXML Parallel::ForkManager File::Copy::Recursive \
    File::Which IPC::System::Simple Text::CSV
