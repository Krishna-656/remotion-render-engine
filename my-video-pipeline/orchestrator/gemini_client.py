"""Shared multi-model + multi-key Gemini REST client with automatic quota/error fallback."""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Callable

import requests

DEFAULT_GEMINI_TEXT_MODELS: tuple[str, ...] = (
    "gemini-3.8-flash",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
)


def parse_json_lenient(raw_text: str) -> Any:
    """Parse JSON from LLM output, stripping markdown fences and trailing commas."""
    text = raw_text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    try:
        return json.loads(text, strict=False)
    except json.JSONDecodeError:
        pass

    # Extract outermost JSON object or array if surrounded by prose
    obj_start, obj_end = text.find("{"), text.rfind("}")
    arr_start, arr_end = text.find("["), text.rfind("]")
    candidate = text
    if obj_start != -1 and obj_end > obj_start and (arr_start == -1 or obj_start < arr_start):
        candidate = text[obj_start : obj_end + 1]
    elif arr_start != -1 and arr_end > arr_start:
        candidate = text[arr_start : arr_end + 1]

    # Remove trailing commas before closing } or ]
    cleaned = re.sub(r",(\s*[}\]])", r"\1", candidate)
    return json.loads(cleaned, strict=False)

GEMINI_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}
GEMINI_MODEL_ROLLOVER_STATUSES = {403, 404, 429}


def mask_api_key(key: str) -> str:
    """Mask an API key for safe logging."""
    if len(key) <= 8:
        return "***"
    return f"{key[:4]}...{key[-4:]}"


def get_gemini_text_models(preferred: str | None = None) -> tuple[str, ...]:
    """Return ordered list of Gemini text models from GEMINI_TEXT_MODELS env or defaults."""
    raw = os.getenv("GEMINI_TEXT_MODELS", "").strip()
    if raw:
        models = [m.strip() for m in raw.split(",") if m.strip()]
    else:
        models = list(DEFAULT_GEMINI_TEXT_MODELS)
    if preferred and preferred in models:
        models = [preferred] + [m for m in models if m != preferred]
    elif preferred:
        models = [preferred] + models
    return tuple(dict.fromkeys(models))


def post_gemini_generate_content(
    payload: dict[str, Any],
    api_keys: list[str],
    *,
    models: tuple[str, ...] | None = None,
    timeout: tuple[int, int] | int = (10, 45),
    max_attempts_per_key: int = 2,
    label: str = "Gemini",
    post_fn: Callable[..., requests.Response] = requests.post,
) -> tuple[requests.Response, str]:
    """Call Gemini generateContent across models and API keys with automatic fallback.

    Returns ``(response, model_used)`` on HTTP 2xx, or raises ``RuntimeError`` with the
    most informative error after exhausting all keys and fallback models.
    """
    model_chain = models or get_gemini_text_models()
    valid_keys = [k for k in api_keys if k and "replace" not in k]
    if not valid_keys:
        raise ValueError("No valid Gemini API keys provided.")

    last_error: Exception | None = None

    for model_idx, model in enumerate(model_chain):
        request_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        server_failures_on_model = 0
        for key_idx, current_key in enumerate(valid_keys):
            key_label = mask_api_key(current_key)
            key_attempts = (
                min(2, max_attempts_per_key)
                if server_failures_on_model > 0
                else max_attempts_per_key
            )
            key_hit_server_error = False
            for attempt in range(key_attempts):
                try:
                    response = post_fn(
                        request_url,
                        headers={
                            "Content-Type": "application/json",
                            "x-goog-api-key": current_key,
                        },
                        json=payload,
                        timeout=timeout,
                    )
                except requests.RequestException as exc:
                    last_error = exc
                    key_hit_server_error = True
                    if attempt + 1 < key_attempts:
                        delay = min(2 ** (attempt + 1), 16)
                        print(
                            f"{label} request on {model} failed ({exc}); "
                            f"retrying ({attempt + 2}/{key_attempts}) in {delay}s."
                        )
                        time.sleep(delay)
                        continue
                    break

                if response.ok:
                    return response, model

                try:
                    err_obj = response.json().get("error", {})
                except ValueError:
                    err_obj = {}
                err_msg = err_obj.get("message") if isinstance(err_obj, dict) else None
                detail = f": {err_msg[:400]}" if isinstance(err_msg, str) and err_msg else ""
                last_error = RuntimeError(
                    f"{label} request on {model} failed with HTTP {response.status_code}{detail}"
                )

                if response.status_code in GEMINI_MODEL_ROLLOVER_STATUSES:
                    if response.status_code == 404:
                        print(f"{label}: model {model} unavailable (HTTP 404); rolling over to next model...")
                        break
                    if key_idx + 1 < len(valid_keys):
                        print(
                            f"{label} on {model} returned HTTP {response.status_code} on key {key_label}; "
                            f"rolling over to next key ({key_idx + 2}/{len(valid_keys)})..."
                        )
                        break
                    if model_idx + 1 < len(model_chain):
                        print(
                            f"{label} on {model} returned HTTP {response.status_code} on all keys; "
                            f"falling back to {model_chain[model_idx + 1]}..."
                        )
                    break

                if response.status_code >= 500:
                    key_hit_server_error = True

                if (
                    response.status_code not in GEMINI_RETRYABLE_STATUSES
                    or attempt + 1 == key_attempts
                ):
                    break

                delay = min(2 ** (attempt + 1), 16)
                print(
                    f"{label} on {model} returned HTTP {response.status_code}; "
                    f"retrying ({attempt + 2}/{key_attempts}) in {delay}s."
                )
                time.sleep(delay)

            # On 404, no need to test remaining keys for the same missing model.
            if last_error and "HTTP 404" in str(last_error):
                break
            if key_hit_server_error:
                server_failures_on_model += 1
                # 5xx/timeouts indicate model-wide overload, not a per-key issue; roll over after 2 keys.
                if server_failures_on_model >= 2 and model_idx + 1 < len(model_chain):
                    print(
                        f"{label}: {model} overloaded/timed out across {server_failures_on_model} keys; "
                        f"falling back to {model_chain[model_idx + 1]}..."
                    )
                    break

    if last_error is not None:
        raise last_error
    raise RuntimeError(f"All {label} models and API keys failed.")
