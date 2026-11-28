from __future__ import annotations

import shutil
from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = SERVER_DIR.parent


def _default_orca() -> str:
    for candidate in (
        shutil.which("orca-slicer"),
        r"C:\Program Files\OrcaSlicer\orca-slicer.exe",
        "/opt/orca/orca-slicer",
        "/usr/bin/orca-slicer",
    ):
        if candidate and Path(candidate).exists():
            return candidate
    return ""


MUSE_DEFAULTS = {"model_designer": "muse-spark-1.3-contributor", "model_designer_hard": "muse-wonder-1.0",
                 "model_fast": "muse-spark-1.3-contributor", "model_free": "muse-spark-1.3-contributor",
                 "model_audio": "muse-spark-1.2", "model_image": "muse-image-1.0", "model_voice": "muse-voice-transcribe-1.0"}
# Each provider's own models wherever FW_MODEL_* is left at the Muse default (checked live against each provider's
# model list, 2026-11-28). SAM 3.1 (photo measuring, face blur) exists only on the Meta Model API: those need META_API_KEY.
PROVIDER_MODELS = {
    "openai": {"model_designer": "gpt-5.6-sol", "model_designer_hard": "gpt-5.6-sol", "model_fast": "gpt-5.4-mini",
               "model_free": "gpt-5.4-mini", "model_audio": "gpt-5.4-mini", "model_image": "gpt-image-1", "model_voice": "gpt-4o-transcribe"},
    "claude": {"model_designer": "claude-sonnet-5-5", "model_designer_hard": "claude-opus-5-5", "model_fast": "claude-haiku-5-5",
               "model_free": "claude-haiku-5-5", "model_audio": "claude-haiku-5-5", "model_image": "", "model_voice": ""},
    "gemini": {"model_designer": "gemini-3.8-flash", "model_designer_hard": "gemini-3.1-pro-preview", "model_fast": "gemini-3.8-flash",
               "model_free": "gemini-3.8-flash", "model_audio": "gemini-3.8-flash", "model_image": "imagen-4.0-generate-001",
               "model_voice": "gemini-3.8-flash"},
    "openrouter": {"model_designer": "anthropic/claude-sonnet-5.5", "model_designer_hard": "anthropic/claude-opus-5.5",
                   "model_fast": "google/gemini-3.8-flash", "model_free": "google/gemini-3.8-flash", "model_audio": "google/gemini-3.8-flash",
                   "model_image": "", "model_voice": "google/gemini-3.8-flash"},
    "huggingface": {"model_designer": "Qwen/Qwen3.5-397B-A17B", "model_designer_hard": "Qwen/Qwen3.5-397B-A17B",
                    "model_fast": "Qwen/Qwen3.5-35B-A3B", "model_free": "Qwen/Qwen3.5-35B-A3B", "model_audio": "Qwen/Qwen3.5-35B-A3B",
                    "model_image": "", "model_voice": ""},
}
# Meta first, then the order below, when several keys are set and FW_LLM_PROVIDER names none
PROVIDER_ORDER = ("openai", "claude", "gemini", "openrouter", "huggingface")


class Settings(BaseSettings):
    # The key may live in the repo .env or one level up (kept outside the repo).
    model_config = SettingsConfigDict(
        env_file=(REPO_DIR.parent / ".env", REPO_DIR / ".env"),
        env_prefix="FW_",
        extra="ignore",
    )

    meta_api_key: str = Field(default="", validation_alias=AliasChoices("META_API_KEY", "META_KEY", "FW_META_API_KEY"))
    meta_base_url: str = "https://api.meta.ai/v1"
    # Another provider in place of the Meta Model API: set its key (Meta wins when its key is set too), or pick one with
    # FW_LLM_PROVIDER=meta|openai|claude|gemini|openrouter|huggingface. Models default per provider (PROVIDER_MODELS);
    # FW_MODEL_* override. OpenAI speaks the Responses API like Meta; Claude goes through the Anthropic SDK; Gemini,
    # OpenRouter and Hugging Face through Chat Completions (llm/client.py translates).
    llm_provider: str = ""
    openai_api_key: str = Field(default="", validation_alias=AliasChoices("OPENAI_API_KEY", "FW_OPENAI_API_KEY"))
    openai_base_url: str = "https://api.openai.com/v1"
    gemini_api_key: str = Field(default="", validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY", "FW_GEMINI_API_KEY"))
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    anthropic_api_key: str = Field(default="", validation_alias=AliasChoices("ANTHROPIC_API_KEY", "CLAUDE_API_KEY", "FW_ANTHROPIC_API_KEY"))
    openrouter_api_key: str = Field(default="", validation_alias=AliasChoices("OPENROUTER_API_KEY", "FW_OPENROUTER_API_KEY"))
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    huggingface_api_key: str = Field(default="", validation_alias=AliasChoices("HF_TOKEN", "HUGGINGFACE_API_KEY", "FW_HUGGINGFACE_API_KEY"))
    huggingface_base_url: str = "https://router.huggingface.co/v1"
    # price per million tokens for models missing from llm/pricing.py, so budgets still hold (set your model's real price)
    llm_price_in_per_m: float = 2.0
    llm_price_out_per_m: float = 10.0

    data_dir: Path = REPO_DIR / "data"
    public_url: str = "http://localhost:5400"
    # reverse proxies in front of the API that append the address they see to X-Forwarded-For: the visitor's address is
    # the entry this many places from the right, so whatever a visitor writes further left never counts. The container
    # sets 1 (one TLS proxy in front, see Containerfile). -1: one when uvicorn trusts every sender (FORWARDED_ALLOW_IPS="*":
    # uvicorn then takes the leftmost entry, which the visitor writes), else none (uvicorn's pick stands)
    proxy_hops: int = -1
    # vite's port when it serves the web app next to the API (dev.ps1 sets it): pages opened here go there
    web_dev_port: int = 0

    # model routing
    model_designer: str = "muse-spark-1.3-contributor"
    model_designer_hard: str = "muse-wonder-1.0"
    model_fast: str = "muse-spark-1.3-contributor"
    model_free: str = "muse-spark-1.3-contributor"
    model_audio: str = "muse-spark-1.2"
    model_sam: str = "sam-3.1"
    model_image: str = "muse-image-1.0"
    model_voice: str = "muse-voice-transcribe-1.0"
    # optional open-weights endpoint (OpenAI-compatible: vLLM/SGLang on Modal or Baseten)
    open_base_url: str = ""
    open_api_key: str = ""
    open_model: str = ""
    # roles the open model takes when it is configured (comma-separated); snap naming stays on Muse Spark (latency)
    open_roles: str = "critic,classify,english"
    open_timeout_s: float = 60.0
    # its price per million tokens (0: self-hosted or unknown)
    open_price_in_per_m: float = 0.0
    open_price_out_per_m: float = 0.0
    # route the independent critic to another model, e.g. the open-weights one
    model_critic: str = ""
    # the LLM device reviewer (agent/device_review.py) gating a device's finish: off since 2026-11-03 (it passed broken
    # devices and raised false majors); the designer checks itself against device_checklists instead. FW_DEVICE_REVIEWER=1
    device_reviewer: bool = False

    # budgets (USD)
    daily_budget_usd: float = 25.0
    # what anonymous visitors may spend of it together: the rest stays for people with a sign-in link (judges, Telegram)
    # however many addresses the anonymous traffic comes from
    anon_budget_share: float = 0.75
    max_iterations: int = 8
    # wall-clock deadlines (s): past it a job wraps up, a minute later it is stopped
    design_deadline_s: float = 600
    device_deadline_s: float = 1200  # a whole device: board, case, firmware and its tests; 4 of 13 harder ones ran out at 600 on 2026-11-04
    side_deadline_s: float = 180
    # how long a question waits for an answer; the wait does not count toward the deadline
    ask_timeout_s: float = 180

    # blur faces in uploaded photos before any model sees them
    blur_faces: bool = True

    node_bin: str = Field(default_factory=lambda: shutil.which("node") or "node")
    geom_workers: int = 2
    # PCB pipeline (packages/pcb, its own npm package): the server runs only <pcb_dir>/dist (npm run bundle)
    pcb_dir: Path = REPO_DIR / "packages" / "pcb"
    pcb_pool_size: int = 1
    pcb_timeout: float = 90.0
    orca_bin: str = Field(default_factory=_default_orca)
    orca_profiles: Path = Path(r"C:\Program Files\OrcaSlicer\resources\profiles")

    partner_api_url: str = ""
    partner_api_key: str = ""
    telegram_token: str = ""
    # Atlassian (Forge app in atlassian/): the shared secret its functions send as a bearer token; empty turns the
    # /api/atlassian endpoints off. Every Jira/Confluence site gets one service user on this plan
    atlassian_secret: str = ""
    atlassian_tier: str = "pro"

    @model_validator(mode="after")
    def _provider_models(self) -> "Settings":
        """The provider in use, and its own models wherever FW_MODEL_* left the Muse default."""
        p = (self.llm_provider or "").strip().lower()
        if p not in PROVIDER_MODELS and p != "meta":
            p = "meta" if self.meta_api_key else next((q for q in PROVIDER_ORDER if self._keys()[q]), "meta")
        self.llm_provider = p
        for field, name in PROVIDER_MODELS.get(p, {}).items():
            if getattr(self, field) == MUSE_DEFAULTS[field]:
                setattr(self, field, name)
        return self

    def _keys(self) -> dict[str, str]:
        return {"meta": self.meta_api_key, "openai": self.openai_api_key, "claude": self.anthropic_api_key, "gemini": self.gemini_api_key,
                "openrouter": self.openrouter_api_key, "huggingface": self.huggingface_api_key}

    @property
    def llm_key(self) -> str:
        return self._keys().get(self.llm_provider, "")

    @property
    def llm_base_url(self) -> str:
        return {"openai": self.openai_base_url, "gemini": self.gemini_base_url, "openrouter": self.openrouter_base_url,
                "huggingface": self.huggingface_base_url}.get(self.llm_provider, self.meta_base_url)

    @property
    def geom_dir(self) -> Path:
        return REPO_DIR / "packages" / "geom"

    @property
    def standards_path(self) -> Path:
        return self.geom_dir / "src" / "standards.json"


@lru_cache
def settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    (s.data_dir / "files").mkdir(exist_ok=True)
    return s
