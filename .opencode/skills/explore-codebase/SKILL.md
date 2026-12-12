---
name: Explore codebase
description: Systematic way to map an unfamiliar repository and find its real build, test and lint commands
---

1. Top level first: list the root, read README, CONTRIBUTING, Makefile, package.json / pyproject.toml / setup.cfg /
   pom.xml / build.gradle / go.mod / Cargo.toml, and CI files (.github/workflows/*, .gitlab-ci.yml, Jenkinsfile).
   CI files show the exact commands the maintainers trust.
2. Find the tests: glob for `test_*.py`, `*_test.py`, `*.test.ts`, `*.spec.ts`, `*Test.java`, `*_test.go`.
   Open two of them to learn the framework, fixtures and naming.
3. Find the core: open the main package/module, the entry point, and one end-to-end feature path.
4. Commands, in order of trust: CI file > Makefile/tox/nox/package scripts > README > framework default.
   - Python: prefer the project's own runner (tox, nox, make test, hatch, uv run pytest). If there is a
     virtualenv need, `uv venv && uv pip install -e ".[test]"` (or the documented extras / requirements file).
   - Node: `npm ci` (or pnpm/yarn if their lockfile exists), then `npm test -- --watchAll=false` style non-interactive flags.
   - Java: `mvn -q -B test` or `./gradlew test --no-daemon`.
   - Go: `go test ./...`.
5. Every command must be non-interactive and run from the repository root.
6. Keep notes short and factual; other agents read them with a small context window.
