"""The llm node: one prompt, optional JSON schema, retries and usage logging."""

import json
import time

from jsonschema import ValidationError, validate
from jsonschema.validators import validator_for

from relay.api import RetryableError, backoff, post, resolve_model


def run_llm(inputs: dict) -> dict:
    model = resolve_model(inputs, "RELAY_MODEL")
    schema = inputs.get("schema") or None
    if schema:
        validator_for(schema).check_schema(schema)  # fail before spending tokens

    messages = []
    if inputs.get("system"):
        messages.append({"role": "system", "content": inputs["system"]})
    messages.append({"role": "user", "content": inputs["prompt"]})

    payload = {"model": model, "temperature": inputs.get("temperature", 0)}
    if schema:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "output", "schema": schema},
        }

    attempts = max(0, int(inputs.get("max_retries", 2))) + 1
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    started = time.perf_counter()

    def elapsed() -> int:
        return round((time.perf_counter() - started) * 1000)

    def log(status: str, attempt: int):
        print(
            f"[llm] model={model} status={status} attempts={attempt} "
            f"prompt_tokens={usage['prompt_tokens']} "
            f"completion_tokens={usage['completion_tokens']} latency_ms={elapsed()}"
        )

    for attempt in range(1, attempts + 1):
        text = None
        try:
            reply = post(
                "/chat/completions",
                {**payload, "messages": messages},
                inputs.get("timeout", 120),
            )
            # Count tokens for every attempt, including rejected replies.
            for key in usage:
                usage[key] += (reply.get("usage") or {}).get(key) or 0
            text = reply["choices"][0]["message"]["content"] or ""
            data = None
            if schema:
                data = json.loads(text)
                validate(data, schema)
        except (RetryableError, json.JSONDecodeError, ValidationError) as exc:
            reason = getattr(exc, "message", str(exc))
            print(f"[llm] attempt {attempt}/{attempts} failed: {reason}")
            if attempt == attempts:
                log("failed", attempt)
                raise RuntimeError(f"LLM failed after {attempt} attempts: {reason}")
            if text is None:
                backoff(attempt)  # transport problem
            else:
                # Bad output: show the model what was wrong.
                messages = messages + [
                    {"role": "assistant", "content": text},
                    {
                        "role": "user",
                        "content": f"That reply was invalid: {reason}. "
                        "Reply with only JSON that matches the schema.",
                    },
                ]
        except Exception:
            log("failed", attempt)
            raise
        else:
            log("ok", attempt)
            return {
                "text": text,
                "data": data,
                **usage,
                "latency_ms": elapsed(),
                "attempts": attempt,
            }
