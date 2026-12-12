# 0012. Every service is booted and smoke-tested before publish

Date: 2026-12-11

## Status
Accepted

## Context
Unit tests can pass while the app fails to boot (bad config, missing build step, a route not mounted).
"The build that works" is the tie-break. Docker is not guaranteed on the build machine.

## Decision
A smoke-test stage (internal key `deploy`) after docs builds the app (`build_cmd`), starts it with the project's own `start_cmd` on a free
local port (`PORT`), waits up to 90 s for a 200 on `health_path` (or /health, /healthz, /api/health, /), runs the
explorer's `smoke_checks` (for example `GET /api/projects → 401` without a token), then stops the whole process
group. Libraries and CLIs have no start command and are skipped. The result is shown in the UI, commented on the
ticket and is a Definition of Done item; it does not fail the run.

## Consequences
- A green run means the app also boots and answers, not only that unit tests pass.
- Production path: the same checks run against a container (`docker run`) or a Kubernetes preview namespace
  (Tekton task: build image → deploy → smoke → tear down), with no change to the check definitions.
