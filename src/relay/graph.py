"""Draw a workflow in the terminal, with port connections inside each node."""

from graphtty import AsciiEdge, AsciiGraph, AsciiNode, render

from relay.models.workflow import Workflow


def draw(workflow: Workflow) -> str:
    nodes = []
    for node in workflow.nodes.values():
        ports = [
            f"{e.target_port} <- {e.source_node}.{e.source_port}"
            for e in workflow.edges
            if e.target_node == node.id
        ]
        if node.type == "start":
            ports = [f"out: {p}" for p in node.config.get("params") or []]
        nodes.append(
            AsciiNode(
                id=node.id,
                name=node.id,
                type=node.type,
                description=", ".join(ports),
            )
        )
    # One line per pair of nodes; the ports are listed in the target box.
    pairs = dict.fromkeys((e.source_node, e.target_node) for e in workflow.edges)
    edges = [AsciiEdge(source=s, target=t) for s, t in pairs]
    return render(AsciiGraph(nodes=nodes, edges=edges))
