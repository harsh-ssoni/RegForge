import os
import time
import httpx
import logging

from app.core.config import settings
from app.services.model_config_service import model_config_service
from app.observability import metrics

logger = logging.getLogger(__name__)

_resolved_ollama_base: str | None = None


def get_ollama_base_url() -> str:
    """
    Resolve the Ollama base URL.
    - Inside Docker: connects to 'http://ollama:11434' via Docker network.
    - Outside Docker (local host): automatically falls back to 'http://localhost:11434'
      if the 'ollama' Docker container hostname cannot be resolved directly from the host.
    """
    global _resolved_ollama_base
    if _resolved_ollama_base:
        return _resolved_ollama_base

    base = (getattr(settings, "OLLAMA_BASE_URL", None) or os.getenv("OLLAMA_BASE_URL") or "http://ollama:11434").rstrip("/")

    # If pointing to the Docker service name 'ollama', test if it's reachable directly
    if "ollama:" in base or base.endswith("ollama"):
        try:
            with httpx.Client(timeout=0.8) as client:
                res = client.get(f"{base}/api/version")
                if res.status_code == 200:
                    _resolved_ollama_base = base
                    return base
        except Exception:
            fallback = base.replace("://ollama", "://localhost")
            logger.debug("Ollama Docker hostname not resolved from host; using mapped localhost endpoint: %s", fallback)
            _resolved_ollama_base = fallback
            return fallback

    _resolved_ollama_base = base
    return base


class UserFacingError(RuntimeError):
    """An error whose message is safe and useful to show to the user."""


class ModelNotAvailableError(UserFacingError):
    """The configured model is not pulled in the Ollama daemon."""


class OllamaClient:
    """Server-side client for Ollama inference with dynamic hyperparameter and Docker support."""

    def generate(
        self,
        system: str | None = None,
        prompt: str = "",
        model: str | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        # Load active configuration if not explicitly overridden
        active_params = model_config_service.get_hyperparameters()
        effective_system = system or active_params.get("system_prompt")
        effective_model = model or model_config_service.get_active_model() or settings.OLLAMA_MODEL
        effective_temp = temperature if temperature is not None else active_params.get("temperature", 0.20)
        effective_top_p = top_p if top_p is not None else active_params.get("top_p", 0.85)
        effective_max_tokens = max_tokens if max_tokens is not None else active_params.get("max_output_tokens", 4096)

        base_url = get_ollama_base_url()
        start_time = time.time()
        try:
            response = httpx.post(
                f"{base_url}/api/generate",
                json={
                    "model": effective_model,
                    "system": effective_system,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": effective_temp,
                        "top_p": effective_top_p,
                        "num_predict": effective_max_tokens,
                        "num_ctx": settings.OLLAMA_NUM_CTX,
                    },
                },
                timeout=settings.OLLAMA_GENERATION_TIMEOUT_SECONDS,
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            metrics.OLLAMA_REQUESTS.labels(effective_model, "error").inc()
            if "ollama" in base_url:
                fallback_url = base_url.replace("://ollama", "://localhost")
                logger.warning("Failed connecting to %s, falling back to %s: %s", base_url, fallback_url, exc)
                response = httpx.post(
                    f"{fallback_url}/api/generate",
                    json={
                        "model": effective_model,
                        "system": effective_system,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "temperature": effective_temp,
                            "top_p": effective_top_p,
                            "num_predict": effective_max_tokens,
                            "num_ctx": settings.OLLAMA_NUM_CTX,
                        },
                    },
                    timeout=settings.OLLAMA_GENERATION_TIMEOUT_SECONDS,
                )
            else:
                raise
        duration = time.time() - start_time
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError:
            metrics.OLLAMA_REQUESTS.labels(effective_model, "error").inc()
            if response.status_code == 404:
                # Ollama answers 404 when the requested model isn't pulled.
                raise ModelNotAvailableError(
                    f"The AI model '{effective_model}' is not installed in Ollama. "
                    f"Pull it (ollama pull {effective_model}) or select an installed "
                    "model on the AI Models page, then retry."
                ) from None
            raise
        metrics.OLLAMA_REQUESTS.labels(effective_model, "success").inc()
        metrics.OLLAMA_LATENCY.labels(effective_model).observe(duration)
        data = response.json()
        content = data.get("response")
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Ollama returned an empty documentation response.")

        eval_count = data.get("eval_count", len(content.split()))
        model_config_service.record_inference_telemetry(tokens_generated=eval_count, duration_seconds=duration)

        return content.strip()

