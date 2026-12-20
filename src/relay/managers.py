import copy
from collections import deque
from uuid import uuid4

from relay.constant import NodeStatus
from relay.models.nodeDefination import NodeDefination
from relay.models.workflow import Edge, Node, Workflow
from relay.models.workflowState import NodeState, PortState, WorkflowState
from relay.nodes import BUILTIN_NODES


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


class NodeManager:
    # Maps a port type name to a cast function. Both the vocabulary used by the
    # built-in nodes ("string", "number", ...) and the Python-style names are accepted.
    _cast_fn = {
        "string": str,
        "number": _to_number,
        "boolean": _to_bool,
        "object": dict,
        "list": list,
        "set": set,
        "str": str,
        "int": int,
        "float": float,
        "dict": dict,
        "bool": _to_bool,
    }

    def __init__(self, nodeDefination: NodeDefination):
        self.nodeDefination = nodeDefination

    def _get_inputs(
        self, workflowState: WorkflowState, in_edges: list[Edge], config: dict
    ):
        node_input = copy.deepcopy(config)
        # Fill in port defaults for anything the node config does not set.
        for port in self.nodeDefination.input_ports:
            if port.name not in node_input and port.default_value is not None:
                node_input[port.name] = copy.deepcopy(port.default_value)
        # Values coming from upstream nodes override static config.
        for edge in in_edges:
            source = workflowState.nodeState[edge.source_node]
            node_input[edge.target_port] = source.outputPortState[
                edge.source_port
            ].value
        return node_input

    def _check_required(self, node_input: dict):
        missing = [
            port.name
            for port in self.nodeDefination.input_ports
            if port.required and port.name not in node_input
        ]
        if missing:
            raise ValueError(f"Missing required input(s): {', '.join(missing)}")

    def _cast(self, node_input: dict):
        for port in self.nodeDefination.input_ports:
            k = port.name
            type_ = port.type
            if k not in node_input or node_input[k] is None or type_ == "any":
                continue
            if type_ not in self._cast_fn:
                raise ValueError(f"Port {k!r} has unknown type {type_!r}")
            try:
                node_input[k] = self._cast_fn[type_](node_input[k])
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Input {k!r} cannot be converted to {type_}: {exc}"
                ) from exc
        return node_input

    def is_valid_param(self, input_port: str, value):
        for port in self.nodeDefination.input_ports:
            if port.name == input_port:
                type_ = port.type
                if type_ == "any":
                    return True, 0
                try:
                    self._cast_fn[type_](value)
                    return True, 0
                except Exception:
                    return False, 2
        return False, 1

    def is_valid_port(self, port_name: str, output_ports: bool = False):
        if output_ports:
            ports = self.nodeDefination.output_ports
        else:
            ports = self.nodeDefination.input_ports
        for port in ports:
            if port_name == port.name:
                return True
        return False

    def create_node(self, node_id: str, name: str | None = None):
        if name is None:
            name = node_id
        config = {}
        for port in self.nodeDefination.input_ports:
            if port.default_value is not None:
                config[port.name] = copy.deepcopy(port.default_value)
        return Node(id=node_id, name=name, type=self.nodeDefination.type, config=config)

    def run(self, workflowState: WorkflowState, in_edges: list[Edge], config: dict):
        node_input = self._get_inputs(workflowState, in_edges, config)
        self._check_required(node_input)
        node_input = self._cast(node_input)
        node_output = self.nodeDefination.fn(node_input)
        if not isinstance(node_output, dict):
            raise TypeError(
                f"Node type {self.nodeDefination.type!r} must return a dict, "
                f"got {type(node_output).__name__}"
            )
        return node_input, node_output

    def get_ports(self):
        return {
            "input": self.nodeDefination.input_ports,
            "output": self.nodeDefination.output_ports,
        }


class WorkflowManager:
    def __init__(self, workflow: Workflow):
        self.workflow = workflow
        self._set_node_managers()

    def _set_node_managers(self):
        self.node_managers = {
            nodeDef.type: NodeManager(nodeDef) for nodeDef in BUILTIN_NODES
        }

    # ------------------------------------------------------------------ graph

    def _start_node_id(self) -> str:
        ids = [nid for nid, n in self.workflow.nodes.items() if n.type == "start"]
        if len(ids) != 1:
            raise ValueError(
                f"Workflow must contain exactly one 'start' node, found {len(ids)}"
            )
        return ids[0]

    def _build_graph(self):
        """Return (dependency, dependents): node -> upstream ids / downstream ids."""
        dependency = {nid: [] for nid in self.workflow.nodes}
        dependents = {nid: [] for nid in self.workflow.nodes}
        for edge in self.workflow.edges:
            u, v = edge.source_node, edge.target_node
            if u not in dependency[v]:
                dependency[v].append(u)
                dependents[u].append(v)
        return dependency, dependents

    def validate(self):
        """Raise ValueError if the workflow is structurally invalid."""
        nodes = self.workflow.nodes
        for key, node in nodes.items():
            if key != node.id:
                raise ValueError(f"Node key {key!r} does not match node id {node.id!r}")
            if node.type not in self.node_managers:
                raise ValueError(f"Node {key!r} has unknown type {node.type!r}")
        self._start_node_id()

        for edge in self.workflow.edges:
            for nid in (edge.source_node, edge.target_node):
                if nid not in nodes:
                    raise ValueError(f"Edge {edge.id!r} references unknown node {nid!r}")
            src = nodes[edge.source_node]
            tgt = nodes[edge.target_node]
            if src.type == "start":
                valid_outputs = {"data", *(src.config.get("params") or [])}
                src_ok = edge.source_port in valid_outputs
            else:
                src_ok = self.node_managers[src.type].is_valid_port(
                    edge.source_port, output_ports=True
                )
            if not src_ok:
                raise ValueError(
                    f"Edge {edge.id!r}: node {src.id!r} has no output port "
                    f"{edge.source_port!r}"
                )
            if not self.node_managers[tgt.type].is_valid_port(edge.target_port):
                raise ValueError(
                    f"Edge {edge.id!r}: node {tgt.id!r} has no input port "
                    f"{edge.target_port!r}"
                )

        # Cycle detection (Kahn's algorithm).
        dependency, dependents = self._build_graph()
        indegree = {nid: len(deps) for nid, deps in dependency.items()}
        queue = deque(nid for nid, d in indegree.items() if d == 0)
        seen = 0
        while queue:
            nid = queue.popleft()
            seen += 1
            for child in dependents[nid]:
                indegree[child] -= 1
                if indegree[child] == 0:
                    queue.append(child)
        if seen != len(nodes):
            raise ValueError("Workflow contains a cycle")

    # -------------------------------------------------------------- execution

    @staticmethod
    def _store(ports: dict[str, PortState], data: dict):
        for k, v in (data or {}).items():
            if k in ports:
                ports[k].value = v
            else:
                ports[k] = PortState(id=k, type="any", value=v)

    @staticmethod
    def _skip_downstream(state: WorkflowState, dependents: dict, node_id: str):
        queue = deque(dependents[node_id])
        while queue:
            nid = queue.popleft()
            node_state = state.nodeState[nid]
            if node_state.status == NodeStatus.PENDING:
                node_state.status = NodeStatus.SKIPPED
                queue.extend(dependents[nid])

    def run(self, start_config: dict | None = None):
        self.validate()
        start_id = self._start_node_id()

        # Per-run configs; the workflow definition itself is never mutated.
        configs = {nid: node.config for nid, node in self.workflow.nodes.items()}
        configs[start_id] = {
            **self.workflow.nodes[start_id].config,
            "data": dict(start_config or {}),
        }

        workflow_state = self._create_workflowstate(configs)
        dependency, dependents = self._build_graph()

        while True:
            ready_nodes = [
                nid
                for nid in self.workflow.nodes
                if workflow_state.nodeState[nid].status == NodeStatus.PENDING
                and all(
                    workflow_state.nodeState[dep].status == NodeStatus.DONE
                    for dep in dependency[nid]
                )
            ]
            if not ready_nodes:
                break

            for node_id in ready_nodes:
                node_state = workflow_state.nodeState[node_id]
                if node_state.status != NodeStatus.PENDING:
                    continue  # skipped by a branch earlier in this batch

                node = self.workflow.nodes[node_id]
                in_edges = [e for e in self.workflow.edges if e.target_node == node_id]
                node_state.status = NodeStatus.RUNNING
                try:
                    input_data, output_data = self.node_managers[node.type].run(
                        workflow_state, in_edges, configs[node_id]
                    )
                except Exception as exc:
                    node_state.status = NodeStatus.FAILED
                    node_state.error = f"{type(exc).__name__}: {exc}"
                    self._skip_downstream(workflow_state, dependents, node_id)
                    continue

                self._store(node_state.inputPortState, input_data)
                self._store(node_state.outputPortState, output_data)
                node_state.status = NodeStatus.DONE

                if node.type == "branch":
                    # Only the taken side keeps running; the other side is skipped.
                    inactive = "false" if input_data.get("condition") else "true"
                    for edge in self.workflow.edges:
                        if edge.source_node == node_id and edge.source_port == inactive:
                            target = workflow_state.nodeState[edge.target_node]
                            if target.status == NodeStatus.PENDING:
                                target.status = NodeStatus.SKIPPED
                                self._skip_downstream(
                                    workflow_state, dependents, edge.target_node
                                )
        return workflow_state

    def _create_workflowstate(self, configs: dict[str, dict]):
        run_id = uuid4().hex
        node_states = {}
        for node in self.workflow.nodes.values():
            ports = self.node_managers[node.type].get_ports()
            config = configs[node.id]

            input_port_state = {
                p.name: PortState(id=p.name, type=p.type, value=config.get(p.name))
                for p in ports["input"]
            }
            output_port_state = {
                p.name: PortState(id=p.name, type=p.type, value=None)
                for p in ports["output"]
            }
            if node.type == "start":
                for pname in config.get("params") or []:
                    output_port_state.setdefault(
                        pname, PortState(id=pname, type="any", value=None)
                    )

            node_states[node.id] = NodeState(
                id=node.id,
                type=node.type,
                inputPortState=input_port_state,
                outputPortState=output_port_state,
            )
        return WorkflowState(id=self.workflow.id, runid=run_id, nodeState=node_states)
