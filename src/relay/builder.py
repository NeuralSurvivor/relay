import copy
from uuid import uuid4

from relay.models.workflow import Edge, Node, Workflow
from relay.nodes import NODE_REGISTRY
from relay.utils import parse_value
from relay.validation import cycle_error, edge_errors


class Builder:
    def __init__(self, workflow: Workflow):
        self.workflow = workflow

    def add_node(self, node_id: str, type_: str, name: str | None = None):
        errors = []
        if node_id in self.workflow.nodes:
            errors.append(f"Node id {node_id} already exist")
        if type_ not in NODE_REGISTRY:
            errors.append(f"Node type {type_} does not exist")
        if errors:
            return errors
        if name is None:
            name = node_id
        config = {}
        for port in NODE_REGISTRY[type_].input_ports:
            if port.default_value is not None:
                config[port.name] = copy.deepcopy(port.default_value)
        node = Node(id=node_id, name=name, type=type_, config=config)
        self.workflow.nodes[node_id] = node
        return []

    def remove_node(self, node_id: str):
        if node_id not in self.workflow.nodes:
            return ["Node does not exist"]
        del self.workflow.nodes[node_id]

        edge_idx = []
        for i, edge in enumerate(self.workflow.edges):
            if edge.source_node == node_id or edge.target_node == node_id:
                edge_idx.append(i)

        edge_idx = sorted(edge_idx, reverse=True)
        for i in edge_idx:
            del self.workflow.edges[i]

        return []

    def add_param(self, node_id: str, param: str, value: str):
        node = self.workflow.nodes.get(node_id)
        if node is None:
            return [f"Node {node_id} does not exist"]
        if node.type not in NODE_REGISTRY:
            return [f"Node type {node.type} does not exist"]
        if node.type == "start" and param == "data":
            return ["The start node's data is supplied when the workflow runs"]

        port = next(
            (p for p in NODE_REGISTRY[node.type].input_ports if p.name == param), None
        )
        if port is None:
            return [f"Node {node_id} has no input port {param}"]
        try:
            value = parse_value(value, port.type)
        except ValueError as exc:
            return [f"Invalid value for port {param}: {exc}"]

        if node.type == "start" and param == "params":
            if not isinstance(value, list) or not all(
                isinstance(v, str) for v in value
            ):
                return ["Start params must be a list of strings"]
            errors = self._check_start_ports(node_id, value)
            if errors:
                return errors

        node.config[param] = value
        return []

    def remove_param(self, node_id: str, param: str):
        node = self.workflow.nodes.get(node_id)
        if node is None:
            return [f"Node {node_id} does not exist"]
        if param not in node.config:
            return [f"Param {param} is not set on node {node_id}"]

        default = None
        if node.type in NODE_REGISTRY:
            for port in NODE_REGISTRY[node.type].input_ports:
                if port.name == param:
                    default = port.default_value

        if node.type == "start" and param == "params":
            errors = self._check_start_ports(node_id, default or [])
            if errors:
                return errors

        if default is None:
            del node.config[param]
        else:
            node.config[param] = copy.deepcopy(default)
        return []

    def add_edge(
        self, source_id: str, source_port: str, target_id: str, target_port: str
    ):
        edge = Edge(
            id=uuid4().hex,
            source_node=source_id,
            source_port=source_port,
            target_node=target_id,
            target_port=target_port,
        )
        errors = edge_errors(self.workflow, edge, self.workflow.edges)
        if errors:
            return errors

        self.workflow.edges.append(edge)
        if cycle_error(self.workflow):
            self.workflow.edges.pop()
            return [f"Edge {source_id} -> {target_id} would create a cycle"]
        return []

    def remove_edge(
        self, source_id: str, source_port: str, target_id: str, target_port: str
    ):
        wanted = (source_id, source_port, target_id, target_port)
        remaining = [
            e
            for e in self.workflow.edges
            if (e.source_node, e.source_port, e.target_node, e.target_port) != wanted
        ]
        if len(remaining) == len(self.workflow.edges):
            return ["Edge does not exist"]
        self.workflow.edges[:] = remaining
        return []

    def _check_start_ports(self, node_id: str, params: list):
        available = {"data", *params}
        return [
            f"Cannot remove start param {e.source_port}: "
            f"it is connected to {e.target_node}"
            for e in self.workflow.edges
            if e.source_node == node_id and e.source_port not in available
        ]
