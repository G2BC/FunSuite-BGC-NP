---
name: frontend-mock-data-policy
description: Enforces that mock data is used exclusively for verification and tests, and is never presented or bundled in the running frontend.
---

# Frontend Mock Data & Data Integrity Policy

## Core Mandate
Mock data, dummy heuristics, simulated values, and synthetic fallbacks must be used **ONLY for verification and automated tests**.
**Mock data never should be presented in the running frontend.**

## Strict Frontend Rules
1. **Zero Mock Data in UI Components & Pages**:
   - Running frontend components (`web/src/components/`, `web/src/pages/`, `web/src/context/`) must strictly ingest genuine analysis data (`report.bgcs`, REST API endpoints, real pipeline outputs).
   - No mock data files (e.g., `mockBgcData.ts` or similar fixtures) may be located inside `web/src/` or imported by UI components.
   - No synthetic fallbacks, hardcoded mock logs, fake metrics (e.g., `|| 0.88`, `|| Math.round(totalBgcs * 0.7)`), or placeholder biological records may ever be used as fallbacks when data is missing or empty.

2. **Truthful Dual-Theme Empty States (WCAG 2.2 AA / O3 World)**:
   - When no dataset has been loaded (`bgcs.length === 0`), or when specific features are absent for a cluster (e.g., no synteny coordinates, no Starship transposon, singletons only), components must display explicit, accessible dual-theme empty state messages explaining the absence of data.
   - Never fabricate mock structures, mock radar axes, mock synteny pairs, or fake scores to fill an empty visualizer.

3. **Allowed Scope for Mock Data**:
   - Mock datasets, synthetic sample fixtures, and mock service responses are permitted **exclusively** in automated test files (`web/src/tests/*.test.mjs`, unit tests, schema conformance suites, or scratch test scripts).
   - Tests should continuously verify that no mock data files or references are imported into the runtime application bundle.

## Verification Workflow
Whenever frontend code is added, updated, or refactored:
1. Run automated frontend guidelines and data integrity tests:
   ```bash
   npm --prefix web test
   ```
2. Verify production compilation without mock dependencies:
   ```bash
   npm --prefix web run build
   ```
3. Scan for any accidental mock references in `web/src/`:
   ```bash
   grep -rn "MOCK_" web/src/
   ```

