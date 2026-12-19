"""Catalog of selectable AI models.

Two kinds of models are offered:

* ``server`` models use a provider configured on the backend (Azure OpenAI,
  Mistral, OpenRouter, or a local OpenAI-compatible server such as Ollama).
* ``browser`` models are open-source models that download once and run inside
  the end user's browser using WebLLM + WebGPU. Their prompts are supplied by
  the backend so the pipeline stays in sync, but inference never leaves the
  user's laptop.
"""

from __future__ import annotations

import os
from typing import Optional

from services import ai_engine


WEBLLM_CDN_URL = os.getenv("WEBLLM_CDN_URL", "https://esm.run/@mlc-ai/web-llm@0.2.89")
WEBLLM_REQUIREMENT = "A WebGPU browser (Chrome, Edge, or Safari 18+) with enough GPU memory."

# Model IDs below are part of @mlc-ai/web-llm@0.2.89 prebuiltAppConfig.
BROWSER_MODELS: list[dict] = [
    {
        "id": "browser:qwen2.5-1.5b",
        "provider": "browser",
        "provider_label": "On your laptop",
        "model": "Qwen2.5-1.5B-Instruct-q4f32_1-MLC",
        "label": "Qwen2.5 1.5B (local)",
        "family": "Qwen2.5",
        "location": "device",
        "cost": "Free",
        "params_b": 1.5,
        "download_mb": 1200,
        "vram_mb": 1900,
        "context_window": 4096,
        "speed": "Fast",
        "quality": "Basic",
        "description": "Smallest and fastest local option for older laptops. Downloads once, works offline, and may simplify very long resumes.",
    },
    {
        "id": "browser:llama-3.2-3b",
        "provider": "browser",
        "provider_label": "On your laptop",
        "model": "Llama-3.2-3B-Instruct-q4f32_1-MLC",
        "label": "Llama 3.2 3B (local)",
        "family": "Llama",
        "location": "device",
        "cost": "Free",
        "params_b": 3.0,
        "download_mb": 2000,
        "vram_mb": 2950,
        "context_window": 4096,
        "speed": "Medium",
        "quality": "Good",
        "description": "Balanced local model for laptops with about 3 GB of available GPU memory.",
    },
    {
        "id": "browser:phi-3.5-mini",
        "provider": "browser",
        "provider_label": "On your laptop",
        "model": "Phi-3.5-mini-instruct-q4f32_1-MLC",
        "label": "Phi 3.5 Mini (local)",
        "family": "Phi",
        "location": "device",
        "cost": "Free",
        "params_b": 3.8,
        "download_mb": 2300,
        "vram_mb": 5480,
        "context_window": 4096,
        "speed": "Medium",
        "quality": "Good",
        "description": "Microsoft's compact instruct model, strong at structured JSON output. Needs about 5.5 GB of GPU memory.",
    },
    {
        "id": "browser:deepseek-r1-7b",
        "provider": "browser",
        "provider_label": "On your laptop",
        "model": "DeepSeek-R1-Distill-Qwen-7B-q4f32_1-MLC",
        "label": "DeepSeek R1 Distill 7B (local)",
        "family": "DeepSeek",
        "location": "device",
        "cost": "Free",
        "params_b": 7.0,
        "download_mb": 4500,
        "vram_mb": 5900,
        "context_window": 4096,
        "speed": "Slow",
        "quality": "Strong",
        "description": "Open-source DeepSeek reasoning model distilled into Qwen 7B. Best local quality, but needs about 6 GB of GPU memory and a one-time ~4.5 GB download.",
    },
]

_BROWSER_MODEL_BY_ID = {item["id"]: item for item in BROWSER_MODELS}


def _pretty_model_name(name: str) -> str:
    cleaned = (name or "").strip()
    if not cleaned:
        return "Unknown model"
    if cleaned == "openrouter/free":
        return "OpenRouter Free Router"
    base = cleaned.split("/")[-1]
    base = base.replace(":free", "")
    return base.replace("-", " ").replace("_", " ").strip() or cleaned


def _split_models(raw: str | None) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for part in (raw or "").split(","):
        value = part.strip()
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _status_for(provider: str) -> tuple[bool, str]:
    if ai_engine.provider_credential_source(provider) == "user":
        return True, ""
    remaining = ai_engine._provider_cooldown_remaining(provider)
    if remaining > 0:
        detail = ai_engine._provider_last_error.get(provider, "")
        wait = max(1, int(round(remaining)))
        message = f"Rate-limited. Cooling down for about {wait}s."
        if detail:
            message += f" {detail[:140]}"
        return False, message
    return True, ""


def _server_models() -> list[dict]:
    models: list[dict] = []
    request_creds = ai_engine.get_request_credentials() or {}

    openrouter_source = ai_engine.provider_credential_source("openrouter")
    if openrouter_source != "none":
        using_user_key = openrouter_source == "user"
        user_creds = request_creds.get("openrouter") or {}
        candidates = [
            user_creds.get("model") if using_user_key else "",
            ai_engine.OPENROUTER_MODEL,
        ] + _split_models(os.getenv("OPENROUTER_EXTRA_MODELS", ""))
        available, reason = _status_for("openrouter")
        for model in _split_models(",".join(str(c) for c in candidates if c)):
            is_free = model == "openrouter/free" or model.endswith(":free")
            if using_user_key:
                key_note = " Uses your own OpenRouter API key, stored only in this browser."
            else:
                key_note = " Uses the server's OpenRouter key."
            description = (
                "Free tier via OpenRouter. Shared free models can be rate-limited during busy periods."
                if is_free
                else "Paid model through OpenRouter. Uses your OpenRouter credits."
            ) + key_note
            models.append({
                "id": f"openrouter:{model}",
                "provider": "openrouter",
                "provider_label": "OpenRouter",
                "model": model,
                "label": _pretty_model_name(model),
                "family": "OpenRouter",
                "location": "server",
                "cost": "Free" if is_free else "Paid",
                "params_b": None,
                "download_mb": 0,
                "vram_mb": 0,
                "context_window": None,
                "speed": "Fast",
                "quality": "Good",
                "description": description.strip(),
                "available": available,
                "status": "ready" if available else "rate_limited",
                "status_reason": reason,
                "using_user_key": using_user_key,
                "credential_source": openrouter_source,
            })

    mistral_source = ai_engine.provider_credential_source("mistral")
    if mistral_source != "none":
        using_user_key = mistral_source == "user"
        user_creds = request_creds.get("mistral") or {}
        model = (user_creds.get("model") if using_user_key else "") or ai_engine.MISTRAL_MODEL
        available, reason = _status_for("mistral")
        models.append({
            "id": f"mistral:{model}",
            "provider": "mistral",
            "provider_label": "Mistral AI",
            "model": model,
            "label": _pretty_model_name(model),
            "family": "Mistral",
            "location": "server",
            "cost": "Paid",
            "params_b": None,
            "download_mb": 0,
            "vram_mb": 0,
            "context_window": None,
            "speed": "Fast",
            "quality": "Good",
            "description": (
                "Mistral's hosted small model. Uses your own Mistral API key, stored only in this browser."
                if using_user_key
                else "Mistral's hosted small model. Requires credits on the Mistral account."
            ),
            "available": available,
            "status": "ready" if available else "rate_limited",
            "status_reason": reason,
            "using_user_key": using_user_key,
            "credential_source": mistral_source,
        })

    azure_source = ai_engine.provider_credential_source("azure")
    if azure_source != "none":
        using_user_key = azure_source == "user"
        user_creds = request_creds.get("azure") or {}
        deployment = (
            user_creds.get("deployment") if using_user_key else ""
        ) or ai_engine.AZURE_DEPLOYMENT or "azure-openai"
        available, reason = _status_for("azure")
        models.append({
            "id": f"azure:{deployment}",
            "provider": "azure",
            "provider_label": "Azure OpenAI",
            "model": deployment,
            "label": f"Azure OpenAI ({deployment})",
            "family": "Azure OpenAI",
            "location": "server",
            "cost": "Paid",
            "params_b": None,
            "download_mb": 0,
            "vram_mb": 0,
            "context_window": None,
            "speed": "Fast",
            "quality": "Strong",
            "description": (
                "Your Azure OpenAI deployment. Uses your own Azure key and endpoint, stored only in this browser."
                if using_user_key
                else "Primary hosted Azure OpenAI deployment, if the endpoint is reachable."
            ),
            "available": available,
            "status": "ready" if available else "rate_limited",
            "status_reason": reason,
            "using_user_key": using_user_key,
            "credential_source": azure_source,
        })

    if ai_engine.LOCAL_LLM_ENDPOINT:
        available, reason = _status_for("local")
        model = ai_engine.LOCAL_LLM_MODEL
        models.append({
            "id": f"local:{model}",
            "provider": "local",
            "provider_label": "Local server (Ollama)",
            "model": model,
            "label": f"Local server: {model}",
            "family": "Local server",
            "location": "server",
            "cost": "Free",
            "params_b": None,
            "download_mb": 0,
            "vram_mb": 0,
            "context_window": 4096,
            "speed": "Medium",
            "quality": "Good",
            "description": "Open-source model served by a local Ollama/LM Studio endpoint on the backend machine.",
            "available": available,
            "status": "ready" if available else "rate_limited",
            "status_reason": reason,
        })

    return models


def _browser_models() -> list[dict]:
    models: list[dict] = []
    for item in BROWSER_MODELS:
        entry = dict(item)
        entry.setdefault("available", True)
        entry["status"] = "ready"
        entry["status_reason"] = ""
        entry["requires_webgpu"] = True
        models.append(entry)
    return models


def list_models() -> dict:
    """Return all selectable models plus the recommended default."""
    server = _server_models()
    browser = _browser_models()
    all_models = server + browser

    by_id = {item["id"]: item for item in all_models}
    configured_default = os.getenv("DEFAULT_MODEL_ID", "").strip()
    if configured_default and configured_default in by_id:
        default_id = configured_default
    else:
        available_server = [item for item in server if item.get("available")]
        if available_server:
            default_id = available_server[0]["id"]
        elif server:
            default_id = server[0]["id"]
        else:
            default_id = browser[0]["id"]

    return {
        "models": all_models,
        "default_model_id": default_id,
        "webllm_url": WEBLLM_CDN_URL,
        "webllm_requirement": WEBLLM_REQUIREMENT,
        "server_has_available": any(item.get("available") for item in server),
    }


def get_model(model_id: Optional[str]) -> Optional[dict]:
    """Look up a model registry entry by id."""
    if not model_id:
        return None
    wanted = model_id.strip()
    for item in _server_models() + _browser_models():
        if item["id"] == wanted:
            return item
    return None


def parse_model_id(model_id: Optional[str]) -> Optional[dict]:
    """Split ``provider:model`` into its parts without registry validation."""
    if not model_id or ":" not in model_id:
        return None
    provider, model = model_id.strip().split(":", 1)
    provider = provider.strip().lower()
    model = model.strip()
    if provider not in {"openrouter", "mistral", "azure", "local", "browser"} or not model:
        return None
    return {"id": f"{provider}:{model}", "provider": provider, "model": model}


def resolve_request_model(model_id: Optional[str]) -> Optional[dict]:
    """Return the registry entry for a requested model id or raise ValueError."""
    if not model_id:
        return None
    entry = get_model(model_id)
    if entry is None:
        raise ValueError(f"Unknown model: {model_id}")
    return entry
