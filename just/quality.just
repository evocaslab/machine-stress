# Lint, types, tests and the full quality gate.

# Fast edit loop: fixers, ruff checks, ty on changed files
[group('quality')]
q-fast:
    scripts/quality/gate.sh fast

# Full gate before claiming done: fixers, then all checks and tests; records a pass for a clean tree
[group('quality')]
q-check:
    scripts/quality/gate.sh full

# Tests only (no fixers, no rewriting of files); exit code = test result
[group('quality')]
[positional-arguments]
q-test *args:
    uv run pytest "$@"

# Exit 0 if the current clean tree passed `just q-check` (in any worktree)
[group('quality')]
q-passed:
    scripts/quality/gate.sh passed

# Did the work land? Per commit or branch: ancestor of origin's default branch; also the primary checkout is clean and level
[group('quality')]
[positional-arguments]
q-landed *args:
    scripts/quality/landed-check.sh "$@"

# Format and lint with ruff UNSAFE fixes (the gate uses safe fixes only; review `git diff` after this), then the type-hatch check
[group('quality')]
q-lint:
    uv run ruff format .
    uv run ruff check . --fix --unsafe-fixes
    uv run --script scripts/quality/check_type_hatches.py

# Fail on a `cast` or `# type: ignore` / `# pyright: ignore` without a reason comment (also a gate stage)
[group('quality')]
q-type-hatches:
    uv run --script scripts/quality/check_type_hatches.py

# Check ARCHITECTURE.md: review date, accTitle/accDescr, palette classDefs, classed boxes (also a gate stage)
[group('quality')]
q-architecture:
    uv run --script scripts/docs/check_architecture.py

# Authoritative type check (basedpyright)
[group('quality')]
q-types:
    uv run basedpyright

# Run all pre-commit hooks on all files
[group('quality')]
q-pre-commit-all:
    uv run prek run --all-files

# Dead code, complexity and maintainability report (not in the gate)
[group('quality')]
q-metrics:
    uv run vulture packages --min-confidence 80
    uv run radon cc packages -a -nb
    uv run radon mi packages -nb

# Flag a branch diff that weakens a gate (skipped tests, fewer assertions, --no-verify, raised timeouts, bare suppressions) unless a Gate-change: line records why
[group('quality')]
q-integrity base='':
    scripts/quality/check_gate_integrity.py {{ base }}

# Scan the whole git history for leaked secrets (gitleaks; monthly and when adopting)
[group('quality')]
q-secrets:
    prek run gitleaks-history --hook-stage manual --all-files

# Audit the locked dependencies against OSV (uv audit; needs network; nightly in CI)
[group('quality')]
q-audit:
    uv audit --locked --preview-features audit-command

# Ommascan public-profile scan; needs `ommascan` on PATH and OMMASCAN_RULES (findings: fix them, or record the reason in the item)
[group('quality')]
q-ommascan:
    ommascan scan static . --rules "${OMMASCAN_RULES:?set OMMASCAN_RULES to the ommascan rules directory}" --preset public --format result

# Layer rules of ARCHITECTURE.md (import-linter, direct imports): the pure modules import no I/O module
[group('quality')]
q-boundaries:
    uv run lint-imports

# Check the justfile against the core recipe vocabulary and the shared files against the template (--update syncs them)
[group('quality')]
[positional-arguments]
q-vocabulary *args:
    uv run --script scripts/quality/recipe-vocabulary.py "$@"
