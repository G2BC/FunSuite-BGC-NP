# T666 · f-BGM's environment keeps `pkg_resources`, and its pre-flight looks for it

**Status:** done (t666-fbgm-setuptools-pkg-resources; the spec solves for linux-64 with setuptools 80.10.2; the pre-flight probe read on this Mac's real environments: `funsuite-fbgm` (setuptools 81.0.0) has `pkg_resources`, an environment with setuptools 84.0.0 has none; tests/test_fbgm.py, test_tools.py and test_setup.py pass, 282; the real rebuild and run are the user's on the EBC host)

**Feature:** setup on Linux (the EBC workstation, the Linux pack of 2026-11-02)

## Problem

The first check Starship on the EBC workstation (SSB000003.1, commit 733d99ba) failed in BGC Mining after Step 0, 22 minutes in:

```
File ".../third_party/fbgm/source/src/input_processing/generate_genome_annotation.py", line 1, in <module>
    from pygustus import augustus
File ".../envs/funsuite-fbgm/lib/python3.12/site-packages/pygustus/augustus.py", line 5, in <module>
    from pkg_resources import resource_filename
ModuleNotFoundError: No module named 'pkg_resources'
```

`workflow/envs/fbgm.yaml` did not pin setuptools; the Mac's environment (built earlier) has setuptools 81.0.0, which still ships
`pkg_resources`, and the host's, built on 2026-11-02, took a newer one, which does not (setuptools 84.0.0 has none, measured on the Mac). The
f-BGM pre-flight checks its modules with `importlib.util.find_spec`, which imports nothing, so it found pygustus and reported f-BGM ready.

## Change

- `workflow/envs/fbgm.yaml`: `setuptools<81` (as `corefinder.yaml` and `deeploc2.yaml` already do, for the same reason), with its reason.
- `fbgm.FBGM_RUNTIME_MODULES` and the f-BGM entry of `setup_tools.check_tool_health`: `pkg_resources` is a module of its own
  (`setuptools<81 (pkg_resources, which pygustus imports)`), so an environment without it fails the pre-flight naming setuptools.
- `tests/test_fbgm.py`, CHANGELOG.

Other environments: a scan of every `funsuite-*` environment on the Mac for `import pkg_resources` outside a `try:` found no other one a run
reaches (anndata, werkzeug, sqlalchemy, wrapt and pytz guard theirs; pandas' is a test, sassutils' a WSGI helper, AIMSim's a GUI; ANNEVO's code
never imports torchmetrics).

## Commands

After merging, update the host's checkout (on the Mac: `git -C ~/funsuite-ebc pull` and the rsync of `docs/linux_host.md` §4.1), then on the
host, which rebuilds the f-BGM environment because its spec changed:

```bash
funsuite setup --tools fbgm --skip-snakemake-envs --log-dir /mnt/sda/vogan_lab/alexander/logs
funsuite setup --check-only
```
