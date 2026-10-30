#!/usr/bin/env bash
# `funsuite setup` runs this inside the new environment after creating
# workflow/envs/starfish_toolkit.yaml (Linux); after a manual creation run it once yourself (see
# that file). It is the build.sh of the egluckthaler::starfish 1.1.0 recipe (info/recipe/build.sh
# of starfish-1.1.0-py38_0), run on the commit that package was built from: compile CNEFinder,
# then copy the repository's aux/, main/, bin/, db/ and lib/ into the environment prefix, where
# bin/starfish finds main/ and lib/ (`abs_path($0/../)`). Nothing differs from the recipe:
# CNEFinder's Makefile names Linux's x86_64-conda-linux-gnu-g++, which the env's gxx_linux-64
# provides (starfish_toolkit_macos.post-deploy.sh is the same script with the Mac compiler).
# The reason it is run at all: the package pins metaeuk, hmmer and bedtools exactly, so the
# latest of the three (T569, board decision 65, U28) can only be had by replaying the recipe.
# Environment-creation time only, never at run time. Idempotent: a finished build of this
# commit is left as it is. Run on linux/amd64 by the build of workflow/containers/starfish.def (T583: the
# image runs it in its own copy of this spec's env) and by `funsuite setup` on a Linux host; the macOS twin
# was verified by T569.
set -euo pipefail

commit=37a05449a97a1bdf512d4fafe8342df1d5340bbb
repo=https://github.com/egluckthaler/starfish.git
prefix=${CONDA_PREFIX:?run this inside the activated environment}
marker="$prefix/share/funsuite/starfish-source-commit"

if [ -x "$prefix/bin/starfish" ] && [ -x "$prefix/bin/cnef" ] \
    && [ "$(cat "$marker" 2>/dev/null)" = "$commit" ]; then
    exit 0
fi

src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
git -C "$src" init --quiet starfish
git -C "$src/starfish" fetch --quiet --depth 1 "$repo" "$commit"
git -C "$src/starfish" checkout --quiet FETCH_HEAD
[ "$(git -C "$src/starfish" rev-parse HEAD)" = "$commit" ]

# compile CNEFinder
cd "$src/starfish/CNEFinder"
./pre-install.sh
make -f Makefile
mv cnef ../bin/

# copy git directory structure to conda package location
cd "$src/starfish"
mkdir -p "$prefix/main" "$prefix/aux" "$prefix/bin" "$prefix/db" "$prefix/lib"
cp -r aux/* "$prefix/aux/"
cp -r main/* "$prefix/main/"
cp -r bin/* "$prefix/bin/"
cp -r db/* "$prefix/db/"
cp -r lib/* "$prefix/lib/"

[[ "$("$prefix/bin/starfish" version)" == *"starfish version 1.1.0"* ]]
mkdir -p "$(dirname "$marker")"
printf '%s\n' "$commit" > "$marker"
