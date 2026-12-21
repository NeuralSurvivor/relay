from graphlib import CycleError, TopologicalSorter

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
