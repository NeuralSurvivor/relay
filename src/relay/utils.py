"""Converting values to port types."""

import json


def _to_number(value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text)
        except ValueError:
            return float(text)
    raise TypeError(f"Cannot convert {type(value).__name__} to number")


def _to_bool(value):
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"true", "1", "yes", "y"}:
            return True
        if text in {"false", "0", "no", "n", ""}:
            return False
        raise ValueError(f"Cannot convert {value!r} to boolean")
    return bool(value)


def _load_json(text: str):
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON ({exc.msg} at column {exc.colno})") from exc


def parse_value(raw: str, type_: str):
    """Convert text typed by the user into the Python value for a port type.

    Raises ValueError if the text does not fit the type.
    """
    text = raw.strip()
    # Shell-style single quotes keep the content literal.
    if len(text) >= 2 and text[0] == text[-1] == "'":
        text = text[1:-1]
        if type_ in ("string", "str"):
            return text

    if type_ in ("string", "str"):
        # "..." is read as a JSON string, so spaces and \n can be written.
        if len(text) >= 2 and text[0] == text[-1] == '"':
            return _load_json(text)
        return text

    if type_ in ("number", "float", "int"):
        value = _to_number(text)
        if type_ == "int" and not isinstance(value, int):
            raise ValueError("expected a whole number")
    elif type_ in ("boolean", "bool"):
        value = _to_bool(text)
    elif type_ in ("object", "dict"):
        value = _load_json(text)
        if not isinstance(value, dict):
            raise ValueError('expected a JSON object such as {"key": 1}')
    elif type_ in ("list", "set"):
        value = _load_json(text)
        if not isinstance(value, list):
            raise ValueError('expected a JSON list such as ["a", "b"]')
    elif type_ == "any":
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            # Plain words stay text, but a broken object/list/string is a typo.
            if text.startswith(("{", "[", '"')):
                value = _load_json(text)
            else:
                return text
    else:
        raise ValueError(f"unknown port type {type_!r}")

    # NaN and Infinity cannot be saved as JSON.
    json.dumps(value, allow_nan=False)
    return value
