import json
import operator
import string
import urllib.request
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlparse

from relay.llm import run_llm
from relay.models.node_definition import NodeDefinition, Port
from relay.rag import run_embed, run_retrieve


def _start(inputs: dict) -> dict:
    # Every key of the start data becomes an output port value, and the whole
    # payload is also exposed on the declared "data" port.
    data = inputs.get("data") or {}
    return {**data, "data": data}


def _constant(inputs: dict) -> dict:
    return {"value": inputs.get("value")}


def _branch(inputs: dict) -> dict:
    value = inputs.get("value")
    if inputs.get("condition"):
        return {"true": value, "false": None}
    return {"true": None, "false": value}


def _merge(inputs: dict) -> dict:
    # Rejoins branches: only the taken side supplies a value. "a" wins if both do.
    for name in ("a", "b"):
        if name in inputs:
            return {"value": inputs[name]}
    raise ValueError("merge needs a value on a or b")


_COMPARE_OPS = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}


def _compare(inputs: dict) -> dict:
    op = inputs.get("operator", "==")
    if op not in _COMPARE_OPS:
        raise ValueError(f"Unsupported compare operator: {op!r}")
    return {"result": _COMPARE_OPS[op](inputs["a"], inputs["b"])}


_MATH_OPS = {
    "add": operator.add,
    "subtract": operator.sub,
    "multiply": operator.mul,
    "divide": operator.truediv,
    "modulo": operator.mod,
    "power": operator.pow,
}


def _math(inputs: dict) -> dict:
    op = inputs.get("operation", "add")
    if op not in _MATH_OPS:
        raise ValueError(f"Unsupported math operation: {op!r}")
    return {"result": _MATH_OPS[op](inputs["a"], inputs["b"])}


def _concat(inputs: dict) -> dict:
    sep = inputs.get("separator", "")
    return {"result": sep.join(str(inputs[k]) for k in ("a", "b"))}


class _SafeFormatter(string.Formatter):
    """str.format without attribute/index access (blocks ``{x.__class__}`` tricks)."""

    def get_field(self, field_name, args, kwargs):
        if "." in field_name or "[" in field_name:
            raise ValueError(
                f"Attribute/index access not allowed in template: {field_name!r}"
            )
        return super().get_field(field_name, args, kwargs)


_FORMATTER = _SafeFormatter()


def _template(inputs: dict) -> dict:
    variables = inputs.get("variables") or {}
    return {"result": _FORMATTER.vformat(inputs["template"], (), variables)}


def _text_transform(inputs: dict) -> dict:
    text = str(inputs["text"])
    mode = inputs.get("mode", "lower")
    transforms = {
        "lower": str.lower,
        "upper": str.upper,
        "title": str.title,
        "strip": str.strip,
    }
    if mode not in transforms:
        raise ValueError(f"Unsupported text mode: {mode!r}")
    return {"result": transforms[mode](text)}


def _json_parse(inputs: dict) -> dict:
    return {"data": json.loads(inputs["text"])}


def _json_stringify(inputs: dict) -> dict:
    return {"text": json.dumps(inputs["data"], indent=inputs.get("indent"))}


def _get_value(inputs: dict) -> dict:
    current: Any = inputs["data"]
    for part in str(inputs["path"]).split("."):
        if isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                current = None
        elif isinstance(current, dict):
            current = current.get(part)
        else:
            current = None
        if current is None:
            break
    return {"value": current if current is not None else inputs.get("fallback")}


def _length(inputs: dict) -> dict:
    return {"length": len(inputs["value"])}


_ALLOWED_SCHEMES = {"http", "https"}


def _parse_body(raw: bytes) -> Any:
    text = raw.decode("utf-8", errors="replace")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _http_request(inputs: dict) -> dict:
    url = inputs["url"]
    if urlparse(url).scheme.lower() not in _ALLOWED_SCHEMES:
        raise ValueError(f"Only http/https URLs are allowed, got: {url!r}")

    body = inputs.get("body")
    data = json.dumps(body).encode() if body is not None else None
    headers = dict(inputs.get("headers") or {})
    if data is not None:
        headers.setdefault("Content-Type", "application/json")

    req = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=inputs.get("method", "GET").upper(),
    )
    try:
        with urllib.request.urlopen(req, timeout=inputs.get("timeout", 30)) as resp:
            return {"status": resp.status, "body": _parse_body(resp.read())}
    except HTTPError as err:
        # Non-2xx is a valid response the workflow can branch on, not a crash.
        return {"status": err.code, "body": _parse_body(err.read())}


def _log(inputs: dict) -> dict:
    print(f"[{inputs.get('label', 'log')}] {inputs.get('value')}")
    return {"value": inputs.get("value")}


BUILTIN_NODES: list[NodeDefinition] = [
    NodeDefinition(
        type="start",
        input_ports=[
            Port(name="data", type="dict"),
            Port(name="params", type="list", required=True, default_value=[]),
        ],
        output_ports=[Port(name="data", type="any")],
        fn=_start,
    ),
    NodeDefinition(
        type="constant",
        input_ports=[Port(name="value", type="any", required=True)],
        output_ports=[Port(name="value", type="any")],
        fn=_constant,
    ),
    NodeDefinition(
        type="branch",
        input_ports=[
            Port(name="condition", type="boolean", required=True),
            Port(name="value", type="any"),
        ],
        output_ports=[Port(name="true", type="any"), Port(name="false", type="any")],
        fn=_branch,
    ),
    NodeDefinition(
        type="merge",
        input_ports=[Port(name="a", type="any"), Port(name="b", type="any")],
        output_ports=[Port(name="value", type="any")],
        fn=_merge,
    ),
    NodeDefinition(
        type="compare",
        input_ports=[
            Port(name="a", type="any", required=True),
            Port(name="b", type="any", required=True),
            Port(name="operator", type="string", default_value="=="),
        ],
        output_ports=[Port(name="result", type="boolean")],
        fn=_compare,
    ),
    NodeDefinition(
        type="math",
        input_ports=[
            Port(name="a", type="number", required=True),
            Port(name="b", type="number", required=True),
            Port(name="operation", type="string", default_value="add"),
        ],
        output_ports=[Port(name="result", type="number")],
        fn=_math,
    ),
    NodeDefinition(
        type="concat",
        input_ports=[
            Port(name="a", type="string", required=True),
            Port(name="b", type="string", required=True),
            Port(name="separator", type="string", default_value=""),
        ],
        output_ports=[Port(name="result", type="string")],
        fn=_concat,
    ),
    NodeDefinition(
        type="template",
        input_ports=[
            Port(name="template", type="string", required=True),
            Port(name="variables", type="object", default_value={}),
        ],
        output_ports=[Port(name="result", type="string")],
        fn=_template,
    ),
    NodeDefinition(
        type="text_transform",
        input_ports=[
            Port(name="text", type="string", required=True),
            Port(name="mode", type="string", default_value="lower"),
        ],
        output_ports=[Port(name="result", type="string")],
        fn=_text_transform,
    ),
    NodeDefinition(
        type="json_parse",
        input_ports=[Port(name="text", type="string", required=True)],
        output_ports=[Port(name="data", type="any")],
        fn=_json_parse,
    ),
    NodeDefinition(
        type="json_stringify",
        input_ports=[
            Port(name="data", type="any", required=True),
            Port(name="indent", type="number"),
        ],
        output_ports=[Port(name="text", type="string")],
        fn=_json_stringify,
    ),
    NodeDefinition(
        type="get_value",
        input_ports=[
            Port(name="data", type="any", required=True),
            Port(name="path", type="string", required=True),
            Port(name="fallback", type="any"),
        ],
        output_ports=[Port(name="value", type="any")],
        fn=_get_value,
    ),
    NodeDefinition(
        type="length",
        input_ports=[Port(name="value", type="any", required=True)],
        output_ports=[Port(name="length", type="number")],
        fn=_length,
    ),
    NodeDefinition(
        type="http_request",
        input_ports=[
            Port(name="url", type="string", required=True),
            Port(name="method", type="string", default_value="GET"),
            Port(name="headers", type="object", default_value={}),
            Port(name="body", type="any"),
            Port(name="timeout", type="number", default_value=30),
        ],
        output_ports=[
            Port(name="status", type="number"),
            Port(name="body", type="any"),
        ],
        fn=_http_request,
    ),
    NodeDefinition(
        type="log",
        input_ports=[
            Port(name="value", type="any"),
            Port(name="label", type="string", default_value="log"),
        ],
        output_ports=[Port(name="value", type="any")],
        fn=_log,
    ),
    NodeDefinition(
        type="llm",
        input_ports=[
            Port(name="prompt", type="string", required=True),
            Port(name="model", type="string"),
            Port(name="system", type="string"),
            Port(name="schema", type="object"),
            Port(name="temperature", type="number", default_value=0),
            Port(name="max_retries", type="number", default_value=2),
            Port(name="timeout", type="number", default_value=120),
        ],
        output_ports=[
            Port(name="text", type="string"),
            Port(name="data", type="any"),
            Port(name="prompt_tokens", type="number"),
            Port(name="completion_tokens", type="number"),
            Port(name="latency_ms", type="number"),
            Port(name="attempts", type="number"),
        ],
        fn=run_llm,
    ),
    NodeDefinition(
        type="embed",
        input_ports=[
            Port(name="text", type="any"),
            Port(name="path", type="string"),
            Port(name="model", type="string"),
            Port(name="collection", type="string", default_value="default"),
            Port(name="source", type="string"),
            Port(name="max_tokens", type="number", default_value=256),
            Port(name="timeout", type="number", default_value=120),
        ],
        output_ports=[
            Port(name="collection", type="string"),
            Port(name="count", type="number"),
            Port(name="latency_ms", type="number"),
        ],
        fn=run_embed,
    ),
    NodeDefinition(
        type="retrieve",
        input_ports=[
            Port(name="query", type="string", required=True),
            Port(name="model", type="string"),
            Port(name="collection", type="string", default_value="default"),
            Port(name="top_k", type="number", default_value=3),
            Port(name="timeout", type="number", default_value=120),
        ],
        output_ports=[
            Port(name="context", type="string"),
            Port(name="matches", type="list"),
            Port(name="latency_ms", type="number"),
        ],
        fn=run_retrieve,
    ),
]

NODE_REGISTRY: dict[str, NodeDefinition] = {n.type: n for n in BUILTIN_NODES}
