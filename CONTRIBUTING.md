# Contributing to `greenlight-mcp`

Thank you for your interest in contributing to `greenlight-mcp`!

---

## 1. Privacy & Zero-PII Policy (Mandatory)

Because this toolkit manages family chores and child routines, contributors **must never** include real personal or household data in code, tests, datasets, screenshots, XML dumps, or commit messages:

- **Synthetic Personas Only**: Use the repository's synthetic personas (`Zee`, `Lex`, `Vladito`, `Ryan`, `Madrea`) and `example.com` email addresses in all examples, docs, and tests.
- **Keep Real Data in `private/` or `backups/`**: Both directories are gitignored by default. Never force-add (`git add -f`) files from `private/`, `backups/`, `scratch/`, or `.env`.
- **Use GitHub Privacy Emails**: We recommend configuring `users.noreply.github.com` for your Git author email before committing.

---

## 2. Local Development Setup

```bash
git clone https://github.com/sonofagl1tch/greenlight-mcp.git
cd greenlight-mcp

uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

---

## 3. Pre-Submission Quality & Security Checks

All Pull Requests must pass linting, static security analysis, type checking, dependency auditing, and the full test suite:

```bash
# 1. Lint & format check (includes flake8-bandit rules)
ruff check src tests
ruff format --check src tests

# 2. Static Application Security Testing (SAST)
bandit -c pyproject.toml -r src/

# 3. Static type checking
mypy src/

# 4. Dependency CVE audit
pip-audit

# 5. Unit & security regression tests
pytest -v
```

---

## 4. Submitting Changes

1. Fork the repository and create a feature branch from `main`.
2. Add unit tests (including negative test cases for any input validation or security boundary changes).
3. Verify `git diff --staged` contains zero tokens, local filesystem paths, or personal data.
4. Open a Pull Request describing the motivation, changes, and verification steps.

By submitting a contribution, you agree that your work is licensed under the [Apache License, Version 2.0](LICENSE).
