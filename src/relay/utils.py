import json
from graphlib import CycleError, TopologicalSorter

from relay.managers import _to_bool, _to_number
from relay.models.workflow import Workflow
from relay.nodes import NODE_REGISTRY


def problem_with_nodes(workflow: Workflow):
    nodes = workflow.nodes.values()
    errors = []
    for node in nodes:
        if node.type == "start":
            continue
        config = node.config
        if node.type not in NODE_REGISTRY:
            errors.append(f"{node.id} has unknown type {node.type}")
            continue
        node_def = NODE_REGISTRY[node.type]
        ports = node_def.input_ports
        for port in ports:
            if port.required and port.name not in config:
                t_id = node.id
                t_port = port.name
                found = False
                for edge in workflow.edges:
                    if t_id == edge.target_node and t_port == edge.target_port:
                        found = True
                        break
                if not found:
                    errors.append(f"{node.id} requires {port.name}")
    return errors


def problem_with_edges(workflow: Workflow):
    nodes = workflow.nodes
    errors = []
    connected = set()
    graph = {node_id: set() for node_id in nodes}

    for edge in workflow.edges:
        source = nodes.get(edge.source_node)
        target = nodes.get(edge.target_node)
        if source is None:
            errors.append(f"Edge {edge.id}: unknown node {edge.source_node}")
        if target is None:
            errors.append(f"Edge {edge.id}: unknown node {edge.target_node}")
        if source is None or target is None:
            continue

        if source.type in NODE_REGISTRY:
            outputs = {p.name for p in NODE_REGISTRY[source.type].output_ports}
            if source.type == "start":
                outputs.update(source.config.get("params") or [])
            if edge.source_port not in outputs:
                errors.append(
                    f"Edge {edge.id}: {source.id} has no output port {edge.source_port}"
                )

        if target.type == "start":
            errors.append(f"Edge {edge.id}: the start node cannot have incoming edges")
        elif target.type in NODE_REGISTRY:
            inputs = {p.name for p in NODE_REGISTRY[target.type].input_ports}
            if edge.target_port not in inputs:
                errors.append(
                    f"Edge {edge.id}: {target.id} has no input port {edge.target_port}"
                )

        key = (edge.target_node, edge.target_port)
        if key in connected:
            errors.append(
                f"Edge {edge.id}: {target.id}.{edge.target_port} is already connected"
            )
        connected.add(key)
        graph[edge.target_node].add(edge.source_node)

    try:
        TopologicalSorter(graph).prepare()
    except CycleError as exc:
        errors.append(f"Workflow contains a cycle: {' -> '.join(exc.args[1])}")

    return errors


def verify(workflow: Workflow):
    errors = []
    starts = sum(node.type == "start" for node in workflow.nodes.values())
    if starts != 1:
        errors.append(f"Workflow must have exactly one start node, found {starts}")
    return errors + problem_with_nodes(workflow) + problem_with_edges(workflow)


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
