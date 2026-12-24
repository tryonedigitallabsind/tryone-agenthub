"""Optional adapter for a model you run yourself with Ollama. No model ships with AgentHub."""
import json

import httpx


class ModelUnavailable(RuntimeError):
    pass


def status(base_url: str) -> dict:
    try:
        response = httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=4, trust_env=False)
        response.raise_for_status()
        return {"available": True, "models": [m["name"] for m in response.json().get("models", [])]}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        return {"available": False, "models": [], "error": f"Ollama is not reachable ({type(exc).__name__})"}


def chat(config, messages: list[dict]) -> str:
    try:
        response = httpx.post(
            f"{config.base_url.rstrip('/')}/api/chat", trust_env=False, timeout=config.timeout_seconds,
            json={"model": config.model, "messages": messages, "stream": False, "format": "json",
                  "options": {"temperature": config.temperature, "num_predict": config.max_tokens}})
        response.raise_for_status()
        return str(response.json()["message"]["content"])
    except httpx.TimeoutException as exc:
        raise ModelUnavailable(f"The model did not answer within {config.timeout_seconds} seconds") from exc
    except httpx.HTTPStatusError as exc:
        raise ModelUnavailable(f"Ollama returned {exc.response.status_code}. Is the model '{config.model}' "
                               "downloaded?") from exc
    except (httpx.HTTPError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ModelUnavailable(f"Ollama is not reachable at {config.base_url}") from exc
