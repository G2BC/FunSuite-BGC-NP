#!/bin/sh
# THE LINUX TWIN of cassis.post-deploy.sh (T662; Snakemake runs it for workflow/envs/cassis_linux.yaml, which the rule picks on Linux: setup_envs.rule_env_file).
# Everything below the six added lines is the text of cassis.post-deploy.sh (the macOS script, unchanged; keep the two in step: tests/test_rule_env_linux_twins.py).
# The added lines do what `setup_envs.perl_xs_build_environment` does for the named environment funsuite-cassis (T658), because Snakemake starts this script
# itself, with `sh` (dash on Debian and Ubuntu) in the activated environment, and conda-forge's perl 5.32.1 cannot then compile Sys::CpuAffinity or List::Util:
#   * its Config.pm finds conda's compiler root in $CC, else $PREFIX, else the directory of $_, which bash exports and dash does not: without any of them it passes
#     `--sysroot=/x86_64-conda-linux-gnu/sysroot` (`fatal error: sys/types.h: No such file or directory`): PREFIX names the environment;
#   * its perl.h includes <xlocale.h>, which glibc dropped in 2.26 and conda-forge's sysroot (2.34) no longer has: a header that includes <locale.h>, in a
#     directory on CPATH (which gcc reads), is the usual fix. The directory lives only while the script runs and nothing it compiles refers to it.
# Snakemake runs this after creating workflow/envs/cassis_linux.yaml (env activated); after a
# manual `conda env create -f workflow/envs/cassis_linux.yaml`, run it once yourself:
#   conda run -n funsuite-cassis sh workflow/envs/cassis_linux.post-deploy.sh
# cassis.pl / cassis_meme.pl import four Perl modules that have no conda package on
# conda-forge or bioconda (checked 2026-09-23): List::AllUtils, Roman, Sys::CpuAffinity and
# Text::Autoformat. They are installed from CPAN here with the environment's own perl and
# cpanm, pinned to the releases current on 2026-09-23 (Sys::CpuAffinity is XS, hence the
# compiler in the env file). Environment-creation time only, never at run time;
# `funsuite setup --check-only` verifies afterwards that every module loads.
# PyPI packages (what the spec's `pip:` section installed before it moved here: an explicit conda package list, which
# Snakemake builds the environment from, carries none). 31 requirements, each `name==version` with the sha256 of every
# file PyPI lists for that version for macOS arm64 and Linux x86-64 (the wheels of this environment's python, and the
# sdist), exactly the set pip had installed in the environment its conda pin was made from. pip installs them WITHOUT
# dependency resolution (--no-deps: the list is complete) and refuses any file whose hash is not listed.
# `scripts/pip_pins.py check --prefix <environment> --script workflow/envs/cassis.post-deploy.sh` compares an
# environment with this list; `scripts/pip_pins.py block --prefix <environment>` writes a new one.
# Then the funsuite package itself, editable, from the repository root: two directories above this script's, which is
# workflow/envs/ when `funsuite setup` runs it and <workdir>/.snakemake/conda/ when Snakemake runs its copy. pip builds
# that install with hatchling from PyPI (pip's build isolation: a build tool that stays out of the environment).
# Environment-creation time only, never at run time.
set -eu
PREFIX="${CONDA_PREFIX:?run this script in the activated funsuite-cassis environment}"
export PREFIX
shim=$(mktemp -d)
trap 'rm -rf "$shim"' EXIT
printf '#include <locale.h>\n' > "$shim/xlocale.h"
export CPATH="$shim${CPATH:+:$CPATH}"
repo=$(cd -P "$(dirname "$0")/../.." && pwd -P)
python -m pip install --no-deps --require-hashes -r /dev/stdin <<'REQ'
annotated-types==0.8.0 \
    --hash=sha256:f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0 \
    --hash=sha256:13b2beaad985e05e2d6407ee4c4f35590b11f8d693a258a561055cac8f64cab7
anyio==4.15.1 \
    --hash=sha256:6152fdbbf9a77fdec97731721bebf7c4c44f7c29b424b0065826173efc7ed101 \
    --hash=sha256:9f28306018cbd6d329e64a36d58256edff76dd996fe423bc957326e578b82a94
click==8.5.0 \
    --hash=sha256:255bc9599cf7748b4b1a446ccc735421bd08a2ae529a8b88597d3de5664ee360 \
    --hash=sha256:ba0d2089de75ea0310e2dde03160e6ca10009947fb95a182f9b54021bb272e34
cloudpickle==3.1.2 \
    --hash=sha256:9acb47f6afd73f60dc1df93bb801b472f05ff42fa6c84167d25cb206be1fbf4a \
    --hash=sha256:7fda9eb655c9c230dab534f1983763de5835249750e85fbcef43aaa30a9a2414
filelock==4.0.3 \
    --hash=sha256:30cd166e2aee2c7534ce2c33c6367c4cd051b8368e20e2c4eb0c34f699bacfab \
    --hash=sha256:87296d60478e14204fd9406e79831400fef76693bae2895deec236c98e87a8aa
fsspec==2026.9.0 \
    --hash=sha256:8dd6e646e99ea382bd85f97a45e6b526a442d79423a7dc673f1e2756d05fcb5f \
    --hash=sha256:0f08147951c8cb31d844c3547d631053b127863b60be04cf06e121333ee0e2fe
h11==0.16.0 \
    --hash=sha256:63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86 \
    --hash=sha256:4e35b956cf45792e4caa5885e69fba00bdbc6ffafbfa020300e549b208ee5ff1
hf-xet==1.6.0 \
    --hash=sha256:f0906082d9932ae0c0057fa194041c22b4e2cdb46b2592ef3b91f020d62a081a \
    --hash=sha256:d62671bb130879cef0ee4c9ebe47a14af6c66ec53e6d84dc15936e5ffdfac82f \
    --hash=sha256:2e58454a340b3556dfa4972d5451aff4fba8dd42a236600ba1a1d2b1514f0fef
httpcore2==2.13.1 \
    --hash=sha256:e1e05d4f25f7d7d496bfb96748f6f4b67657b03da069b3a68c36069f3db73d0a \
    --hash=sha256:e0aa977abe17e69a3b820a24542a6fa88702676d83880b8d194dcd18408e5103
httpx2==2.13.1 \
    --hash=sha256:6dff50fabc270ee5fd25d845d0b078ed20564579744d6d962850975996d2f9a4 \
    --hash=sha256:e48744a19e3af5ee48313d0ce5fe941d5422fae5705ea922a4aabf94d7800dfa
huggingface-hub==2.0.0 \
    --hash=sha256:b3eecb60540c17e8ef94c187104f4a5c0c451afcb9510ba8e17739bedcc2d6dd \
    --hash=sha256:375e5ad35cb3505efbf19c0cdd7e3fbf1e2304b12cd0e6b7fc8d75c6f5484619
idna==3.20 \
    --hash=sha256:ab7ae7122974553370f0bdb919e1a960b2cd1bc1ef0276416d896db81c14582c \
    --hash=sha256:a7db850025b95ded1eae8a46181a1a6c56c92c96f0e2b005d9ff8dc0210cab44
joblib==1.6.0 \
    --hash=sha256:3dbbf9f6e4b592a2357b854608e980fe6390d131d7a82f011a377ef2ebef7aba \
    --hash=sha256:2ccc96785b12046c08fd6d55839c12857831b54a3c1673ffadd2f04bfc4eda03
narwhals==2.26.0 \
    --hash=sha256:29326d74f107c347fd1009bd58e38d9f7c7c5b51e6de97bc93dbc325d9038b54 \
    --hash=sha256:6b9cadca82f375c7e4cf584fdc86ca25da54827307a9c58f94547ee6104b82dd
natsort==8.4.0 \
    --hash=sha256:4732914fb471f56b5cce04d7bae6f164a592c7712e1c85f9ef585e197299521c \
    --hash=sha256:45312c4a0e5507593da193dedd04abb1469253b601ecaf63445ad80f0a1ea581
pandas==3.0.6 \
    --hash=sha256:9dab635a549e58a053c7b0fa054dc0bd7be22f0ed9a720f4a85d5fb993276172 \
    --hash=sha256:0704044b676496b8350e023b09f174a26772456c974a2b11c36bebb558c9490d \
    --hash=sha256:66b07ef7315a31bfe1089cd3d71a7de781c9dca986762d0b4fe7c0ef17465d10
psutil==7.2.2 \
    --hash=sha256:1a7b04c10f32cc88ab39cbf606e117fd74721c831c98a27dc04578deb0c16979 \
    --hash=sha256:076a2d2f923fd4821644f5ba89f059523da90dc9014e85f8e45a5774ca5bc6f9 \
    --hash=sha256:0746f5f8d406af344fd547f1c8daa5f5c33dbc293bb8d6a16d80b4bb88f59372
pydantic==2.13.5 \
    --hash=sha256:346a034f080da3755d8e9cb5e00e8b07de1d39e4f6e2c87d8ab7cafa0b269a73 \
    --hash=sha256:51a9c5f7b2f8e636f04c6cada605d9b6a3bf1348fdf945a3d8869b19bba0ee08
pydantic-core==2.46.5 \
    --hash=sha256:a39ac25a9a2fa4072efdb429833c4a4c8009a51ff9eea3eeae131713cd27991e \
    --hash=sha256:0fc5be0abd4a407e200d844b404e33639a554e7bd0d448e7b9ae181be4789ac2 \
    --hash=sha256:10416c15b8839ecc4ef4d0885da76da6fd0f67333a0eb8aff6d93c4b8f2910fc
pygustus==0.8.3 \
    --hash=sha256:b70303cba0099087be468d41ae2612be98c906b0dcc630a1b35764dd38ced707 \
    --hash=sha256:a81ed4c56f8c2fa76580170069e82576caacf81ecd76b06cda6a0ef1983823cc
pyhmmer==0.12.3 \
    --hash=sha256:fbb25f62b33cbf30aab6dafb4c9f5ffffa110960646846aafea64f3cb7675c26 \
    --hash=sha256:60ac192f3ce69d410e3b0a222715c37a7d5ba0f00091d49b7ce63424071d333c \
    --hash=sha256:0a4b2f5d8c6c106fce8eb77603387aff94ad8ff8ff1c8094f30fb18cb7694d6e
python-dateutil==2.9.0.post0 \
    --hash=sha256:a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427 \
    --hash=sha256:37dd54208da7e1cd875388217d5e00ebd4179249f90fb72437e91a35459a0ad3
pyyaml==6.0.3 \
    --hash=sha256:fc09d0aa354569bc501d4e787133afc08552722d3ab34836a80547331bb5d4a0 \
    --hash=sha256:ba1cc08a7ccde2d2ec775841541641e4548226580ab850948cbfda66a1befcdc \
    --hash=sha256:d76623373421df22fb4cf8817020cbb7ef15c725b9d5e45f17e189bfc384190f
scikit-learn==1.9.1 \
    --hash=sha256:8c14ce41d561f7749f990b41d6703fe02c4669fbc485e598e069e0a1967b488e \
    --hash=sha256:e5d7b18a5b9dca241a74695f3275fa4c895a9dadc72b3d8df5fa9d1083c9b83e \
    --hash=sha256:629cada3e33e2b9bf376cdc7614a47a4140b8aedc1d836579e359736fbd82977
scipy==1.18.1 \
    --hash=sha256:e708533e8b2ae2497d65346538a7dcc92814410b25b81432eac66de0f2af8265 \
    --hash=sha256:7bbf207c4453ce1ad2e00b17313852b33310b83090c2311bdaf97f93c0380d12 \
    --hash=sha256:f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218 \
    --hash=sha256:52c4b7422442aba924d03ad4019852b08a92e64ea187b933135687bfe2747307
six==1.17.0 \
    --hash=sha256:4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274 \
    --hash=sha256:ff70335d468e7eb6ec65b95b99d3a2836546063f63acc5171de367e834932a81
threadpoolctl==3.7.0 \
    --hash=sha256:cd8b60b5641b45c67bbf73c64c843235fc2d8a480c87389f52f5dbee893b86be \
    --hash=sha256:61348cfb77d53b9242e0017029244b559b810c142ced65b4e21eeca1843959a7
tqdm==4.70.1 \
    --hash=sha256:c293e525e6fef9c20e8728fd4612df02a0aa31bb5fe91ecd93e123b1b7bffa73 \
    --hash=sha256:cefd0eca11b2a37a3aee776544d4f4ae913f02688135b5556b8788dfa474afc4
truststore==0.10.4 \
    --hash=sha256:adaeaecf1cbb5f4de3b1959b42d41f6fab57b2b1666adb59e89cb0b53361d981 \
    --hash=sha256:9d91bd436463ad5e4ee4aba766628dd6cd7010cf3e2461756b3303710eebc301
typing-extensions==4.16.0 \
    --hash=sha256:481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8 \
    --hash=sha256:dc983d19a509c94dba722ee6abd33940f7c05a89e243c47e907eb4db6f1a43e5
typing-inspection==0.4.4 \
    --hash=sha256:65b8397ba37ccbce054456aaccddfc91e6e3083c92824df348d96ca832f3f147 \
    --hash=sha256:547274fa6b0a561ccf549cc9524b999a578e737d015d8709d021f9d0d13bea47
REQ
python -m pip install --no-deps -e "$repo"
python -m pip check
cpanm --notest \
    List::AllUtils@0.19 \
    Roman@1.24 \
    Sys::CpuAffinity@1.12 \
    Text::Autoformat@1.75
perl -e 'for my $m (@ARGV) { eval "require $m; 1" or die "cassis_linux.post-deploy.sh: $m did not install\n" }' \
    List::AllUtils Roman Sys::CpuAffinity Text::Autoformat \
    Bio::SeqIO XML::LibXML Parallel::ForkManager File::Copy::Recursive \
    File::Which IPC::System::Simple Text::CSV
