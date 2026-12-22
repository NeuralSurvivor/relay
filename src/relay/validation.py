"""Every check on a workflow's structure. Used by the builder and the engine."""

from graphlib import CycleError, TopologicalSorter

from relay.models.workflow import Edge, Node, Workflow
from relay.nodes import NODE_REGISTRY


def input_ports(node: Node) -> set[str]:
    return {p.name for p in NODE_REGISTRY[node.type].input_ports}


def output_ports(node: Node) -> set[str]:
    ports = {p.name for p in NODE_REGISTRY[node.type].output_ports}
    if node.type == "start":
        ports.update(node.config.get("params") or [])
    return ports


def dependencies(workflow: Workflow) -> dict[str, set[str]]:
    """Node id -> ids of the nodes it reads from."""
    graph = {node_id: set() for node_id in workflow.nodes}
    for edge in workflow.edges:
        if edge.source_node in graph and edge.target_node in graph:
            graph[edge.target_node].add(edge.source_node)
    return graph


def cycle_error(workflow: Workflow) -> str | None:
    try:
        TopologicalSorter(dependencies(workflow)).prepare()
    except CycleError as exc:
        return f"Workflow contains a cycle: {' -> '.join(exc.args[1])}"
    return None


def edge_errors(workflow: Workflow, edge: Edge, earlier: list[Edge]) -> list[str]:
    """Problems with one edge, given the edges that come before it."""
    errors = [
        f"Node {node_id} does not exist"
        for node_id in (edge.source_node, edge.target_node)
        if node_id not in workflow.nodes
    ]
    if errors:
        return errors

    source = workflow.nodes[edge.source_node]
    target = workflow.nodes[edge.target_node]
    if source.type in NODE_REGISTRY and edge.source_port not in output_ports(source):
        errors.append(f"Node {source.id} has no output port {edge.source_port}")
    if target.type == "start":
        errors.append("The start node cannot have incoming edges")
    elif target.type in NODE_REGISTRY and edge.target_port not in input_ports(target):
        errors.append(f"Node {target.id} has no input port {edge.target_port}")
    if any(
        (e.target_node, e.target_port) == (edge.target_node, edge.target_port)
        for e in earlier
    ):
        errors.append(
            f"Input port {edge.target_port} of {target.id} is already connected"
        )
    return errors


def verify(workflow: Workflow) -> list[str]:
    """All problems that stop a workflow from running."""
    errors = []
    starts = sum(node.type == "start" for node in workflow.nodes.values())
    if starts != 1:
        errors.append(f"Workflow must have exactly one start node, found {starts}")

    connected = {(e.target_node, e.target_port) for e in workflow.edges}
    for key, node in workflow.nodes.items():
        if key != node.id:
            errors.append(f"Node key {key} does not match node id {node.id}")
        if node.type not in NODE_REGISTRY:
            errors.append(f"{node.id} has unknown type {node.type}")
            continue
        if node.type == "start":
            continue
        for port in NODE_REGISTRY[node.type].input_ports:
            if (
                port.required
                and port.name not in node.config
                and (node.id, port.name) not in connected
            ):
                errors.append(f"{node.id} requires {port.name}")

    for index, edge in enumerate(workflow.edges):
        errors += [
            f"Edge {edge.id}: {message}"
            for message in edge_errors(workflow, edge, workflow.edges[:index])
        ]

    cycle = cycle_error(workflow)
    if cycle:
        errors.append(cycle)
    return errors
