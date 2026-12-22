from relay.builder import Builder
from relay.models.workflow import Workflow


def make(nodes, edges=()):
    """nodes: {id: (type, {port: text})}; edges: ["a.out b.in", ...]."""
    workflow = Workflow(id="1", name="test", description="")
    builder = Builder(workflow)
    assert builder.add_node("start", "start") == []
    for node_id, (type_, params) in nodes.items():
        assert builder.add_node(node_id, type_) == []
        for port, value in params.items():
            assert builder.add_param(node_id, port, value) == []
    for edge in edges:
        source, target = edge.split()
        errors = builder.add_edge(*source.split("."), *target.split("."))
        assert errors == [], errors
    return workflow
