SHELL := /bin/bash
export PATH := $(HOME)/.opencode/bin:$(HOME)/.local/bin:$(HOME)/.local/node/bin:$(PATH)

REPO ?= ../practice/target
FEATURE ?=
FEATURE_FILE ?=
RUN ?= latest

.PHONY: help setup factory github issues resume ui api web status check test jira-list jira-run jira-watch

help:
	@echo "make setup                                   install Python deps (uv)"
	@echo "make check                                   verify opencode, model and python"
	@echo "make factory REPO=path FEATURE=\"...\"         run the full factory"
	@echo "make factory REPO=path FEATURE_FILE=req.md   feature from a file"
	@echo "make resume RUN=<run_id>                     continue a crashed run"
	@echo "make ui                                      same as make web"
	@echo "make api                                     web API on http://localhost:8600 (FACTORY_API_PORT)"
	@echo "make web                                     build the React UI and serve it + API on http://localhost:8600"
	@echo "make status                                  print latest STATUS.md"
	@echo "make test                                    run the factory's own tests"
	@echo "make github REPO=owner/repo FEATURE_FILE=problem.md   clone a (private) repo, build, push to main"
	@echo "make issues REPO=owner/repo                  watch GitHub issues and build each new one"
	@echo "make jira-list                               Jira tickets ready for the factory (label: factory)"
	@echo "make jira-run REPO=path TICKET=KAN-7         build one Jira ticket"
	@echo "make jira-watch REPO=path                    poll Jira and build ready tickets one by one"

setup:
	uv sync

check:
	@opencode --version
	@uv run python -c "import orchestrator.config as c; s=c.load_settings(); print('model:', s.model); print('opencode:', s.opencode_bin)"

factory:
	@if [ -n "$(FEATURE_FILE)" ]; then \
		caffeinate -i uv run python -m orchestrator.factory --repo "$(REPO)" --feature-file "$(FEATURE_FILE)"; \
	else \
		caffeinate -i uv run python -m orchestrator.factory --repo "$(REPO)" --feature "$(FEATURE)"; \
	fi

resume:
	caffeinate -i uv run python -m orchestrator.factory --resume "$(RUN)"

ui: web

api:
	uv run python api.py

web:
	@if [ -f ui/package.json ]; then cd ui && npm ci && npm run build; else echo "ui/package.json not found: serving API only"; fi
	FACTORY_API_PORT=8600 uv run python api.py

status:
	@cat runs/$(RUN)/STATUS.md

test:
	uv run pytest -q

jira-list:
	uv run python -m orchestrator.tickets list

jira-run:
	caffeinate -i uv run python -m orchestrator.tickets run $(TICKET) --repo $(REPO)

jira-watch:
	caffeinate -i uv run python -m orchestrator.tickets watch --repo $(REPO)

github:
	@if [ -n "$(FEATURE_FILE)" ]; then \
		caffeinate -i uv run python -m orchestrator.factory --github "$(REPO)" --feature-file "$(FEATURE_FILE)"; \
	else \
		caffeinate -i uv run python -m orchestrator.factory --github "$(REPO)" --feature "$(FEATURE)"; \
	fi

issues:
	caffeinate -i uv run python -m orchestrator.github_issues watch --github "$(REPO)" --since-now
