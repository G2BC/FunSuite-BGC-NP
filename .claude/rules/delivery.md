# Delivery checklist (every change)

Per `AGENTS.md`, every change that touches files ends with:

- Documentation reviewed and updated (`README.md`, `docs/`, `config/README.md`) so it matches the code.
- The exact, copy-pasteable command(s) to run and test the feature, with realistic arguments.
- A Conventional Commits message (title + bullet points per modified area). Print it; commit only when asked.
- A remediation card (`docs/remediation/tasks/T*.md`) records its status in its own file: a `**Status:**` line under the title, long text in an `## Outcome` section. Never edit `docs/remediation/README.md` from a card branch (it is an index plus the decisions; stacked branches that edited it conflicted on every pull request).
