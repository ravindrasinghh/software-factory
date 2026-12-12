"""Settings, loaded from environment variables and an optional .env file in the factory root."""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

FACTORY_HOME = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = FACTORY_HOME / ".opencode"
SKILLS_PACK_DIR = FACTORY_HOME / "skills-pack"
RUNS_DIR = FACTORY_HOME / "runs"


def load_dotenv(path: Path) -> None:
    """Minimal .env loader: KEY=VALUE lines; existing environment variables win."""
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value:  # an empty placeholder never hides a value set further down the file
            os.environ.setdefault(key.strip(), value)


def _env_list(name: str) -> list[str]:
    return [item.strip() for item in os.environ.get(name, "").split(",") if item.strip()]


@dataclass
class Settings:
    model: str
    opencode_bin: str
    max_fix_attempts: int
    agent_timeout: int
    gate_timeout: int
    setup_timeout: int
    status_interval_min: int
    status_at: list[str]
    lint_blocking: bool
    # Optional custom OpenAI-compatible endpoint (event day)
    base_url: str
    model_id: str
    overrides: dict[str, str] = field(default_factory=dict)
    fallback_models: list[str] = field(default_factory=list)  # tried in order when a model hits its quota
    floor_url: str = ""          # Factory Floor events endpoint (big screen); empty = off
    floor_token: str = ""
    floor_interval: float = 60.0  # heartbeat period in seconds

    def model_for(self, agent: str) -> str:
        key = "FACTORY_MODEL_" + agent.upper().replace("-", "_")
        return os.environ.get(key, self.model)


def load_settings() -> Settings:
    load_dotenv(FACTORY_HOME / ".env")
    base_url = os.environ.get("FACTORY_BASE_URL", "").strip()
    model_id = os.environ.get("FACTORY_MODEL_ID", "").strip()
    default_model = f"event/{model_id}" if base_url and model_id else "opencode/deepseek-v4.1-flash-free"
    opencode_bin = (
        os.environ.get("FACTORY_OPENCODE_BIN")
        or shutil.which("opencode")
        or str(Path.home() / ".opencode/bin/opencode")
    )
    return Settings(
        model=os.environ.get("FACTORY_MODEL", default_model),
        opencode_bin=opencode_bin,
        max_fix_attempts=int(os.environ.get("FACTORY_MAX_FIX_ATTEMPTS", "4")),
        agent_timeout=int(os.environ.get("FACTORY_AGENT_TIMEOUT", "1200")),
        gate_timeout=int(os.environ.get("FACTORY_GATE_TIMEOUT", "900")),
        setup_timeout=int(os.environ.get("FACTORY_SETUP_TIMEOUT", "900")),
        status_interval_min=int(os.environ.get("FACTORY_STATUS_INTERVAL_MIN", "15")),
        status_at=_env_list("FACTORY_STATUS_AT"),
        lint_blocking=os.environ.get("FACTORY_LINT_BLOCKING", "0") == "1",
        base_url=base_url,
        model_id=model_id,
        fallback_models=_env_list("FACTORY_FALLBACK_MODELS"),
        floor_url=os.environ.get("FACTORY_FLOOR_URL", "").strip(),
        floor_token=os.environ.get("FACTORY_FLOOR_TOKEN", "").strip(),
        floor_interval=float(os.environ.get("FACTORY_FLOOR_INTERVAL", "60")),
        overrides={
            k: os.environ[v]
            for k, v in {
                "setup_cmd": "FACTORY_SETUP_CMD",
                "test_cmd": "FACTORY_TEST_CMD",
                "lint_cmd": "FACTORY_LINT_CMD",
                "build_cmd": "FACTORY_BUILD_CMD",
                "typecheck_cmd": "FACTORY_TYPECHECK_CMD",
            }.items()
            if os.environ.get(v)
        },
    )
