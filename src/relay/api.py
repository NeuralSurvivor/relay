"""Minimal client for an OpenAI-compatible API (Ollama by default).

The server and key come from the environment, never from a workflow, so a
shared workflow cannot send your key somewhere else.
"""

import json
import os
import time
import urllib.request
from urllib.error import HTTPError, URLError

DEFAULT_BASE = "http://localhost:11434/v1"
BACKOFF_SECONDS = 1.0


class RetryableError(RuntimeError):
    """A failure that may succeed if tried again."""


def post(path: str, payload: dict, timeout: float) -> dict:
    base = os.environ.get("RELAY_API_BASE", DEFAULT_BASE).rstrip("/")
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("RELAY_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(
        base + path, data=json.dumps(payload).encode(), headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except HTTPError as err:
        with err:  # close the connection
            detail = err.read().decode(errors="replace")[:300]
        kind = RetryableError if err.code == 429 or err.code >= 500 else RuntimeError
        raise kind(f"API returned {err.code}: {detail}") from err
    except (URLError, TimeoutError, ConnectionError) as err:
        raise RetryableError(f"Could not reach {base}: {err}") from err
    except json.JSONDecodeError as err:
        raise RetryableError("API response was not JSON") from err


def resolve_model(inputs: dict, variable: str) -> str:
    """The node's own model if set, otherwise the one from the environment."""
    model = inputs.get("model") or os.environ.get(variable)
    if not model:
        raise ValueError(f"no model chosen: set {variable} or the node's model")
    return model


def backoff(attempt: int):
    time.sleep(BACKOFF_SECONDS * 2 ** (attempt - 1))
