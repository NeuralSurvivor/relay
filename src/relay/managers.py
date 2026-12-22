import copy
from graphlib import TopologicalSorter
from uuid import uuid4

from relay.constant import NodeStatus
from relay.models.node_definition import NodeDefinition
from relay.models.workflow import Edge, Workflow
from relay.models.workflowState import NodeState, PortState, WorkflowState
from relay.nodes import BUILTIN_NODES
from relay.utils import _to_bool, _to_number
from relay.validation import dependencies, verify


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

    def __init__(self, node_definition: NodeDefinition):
        self.node_definition = node_definition

    def _get_inputs(
        self, workflowState: WorkflowState, in_edges: list[Edge], config: dict
    ):
        node_input = copy.deepcopy(config)
        # Fill in port defaults for anything the node config does not set.
        for port in self.node_definition.input_ports:
            if port.name not in node_input and port.default_value is not None:
                node_input[port.name] = copy.deepcopy(port.default_value)
        # Values coming from upstream nodes override static config. An edge on a
        # branch that was not taken is left out, so config or default applies.
        for edge in in_edges:
            source = workflowState.nodeState[edge.source_node]
            node_input[edge.target_port] = source.outputPortState[
                edge.source_port
            ].value
        return node_input

    def _check_required(self, node_input: dict):
        missing = [
            port.name
            for port in self.node_definition.input_ports
            if port.required and port.name not in node_input
        ]
        if missing:
            raise ValueError(f"Missing required input(s): {', '.join(missing)}")

    def _cast(self, node_input: dict):
        for port in self.node_definition.input_ports:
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

    def run(self, workflowState: WorkflowState, in_edges: list[Edge], config: dict):
        node_input = self._get_inputs(workflowState, in_edges, config)
        self._check_required(node_input)
        node_input = self._cast(node_input)
        node_output = self.node_definition.fn(node_input)
        if not isinstance(node_output, dict):
            raise TypeError(
                f"Node type {self.node_definition.type!r} must return a dict, "
                f"got {type(node_output).__name__}"
            )
        return node_input, node_output

    def get_ports(self):
        return {
            "input": self.node_definition.input_ports,
            "output": self.node_definition.output_ports,
        }


class WorkflowManager:
    def __init__(self, workflow: Workflow):
        self.workflow = workflow
        self._set_node_managers()

    def _set_node_managers(self):
        self.node_managers = {
            d.type: NodeManager(d) for d in BUILTIN_NODES
        }

    def _start_node_id(self) -> str:
        return next(
            nid for nid, n in self.workflow.nodes.items() if n.type == "start"
        )

    # ------------------------------------------------------------- validation

    def validate(self):
        """Raise ValueError if the workflow cannot run."""
        errors = verify(self.workflow)
        if errors:
            raise ValueError("; ".join(errors))

    # -------------------------------------------------------------- execution

    @staticmethod
    def _store(ports: dict[str, PortState], data: dict):
        for k, v in (data or {}).items():
            if k in ports:
                ports[k].value = v
            else:
                ports[k] = PortState(id=k, type="any", value=v)

    def _is_live(self, state: WorkflowState, edge: Edge) -> bool:
        """True if the edge carries a value in this run."""
        source = state.nodeState[edge.source_node]
        if source.status != NodeStatus.DONE:
            return False
        if source.type != "branch":
            return True
        taken = "true" if source.inputPortState["condition"].value else "false"
        return edge.source_port == taken

    def _should_skip(
        self,
        state: WorkflowState,
        node_id: str,
        in_edges: list[Edge],
        live: list[Edge],
        config: dict,
    ) -> bool:
        """Skip a node that no path reached, or that lacks a required input."""
        if not in_edges:
            return False
        if not live:
            return True
        definition = self.node_managers[state.nodeState[node_id].type].node_definition
        required = {p.name for p in definition.input_ports if p.required}
        connected = {e.target_port for e in in_edges}
        fed = {e.target_port for e in live} | set(config)
        return bool((required & connected) - fed)

    def run(self, start_config: dict | None = None):
        self.validate()
        start_id = self._start_node_id()

        # Per-run configs; the workflow definition itself is never mutated.
        configs = {nid: node.config for nid, node in self.workflow.nodes.items()}
        configs[start_id] = {
            **self.workflow.nodes[start_id].config,
            "data": dict(start_config or {}),
        }

        state = self._create_workflowstate(configs)
        graph = dependencies(self.workflow)
        # Nodes that failed, or sit downstream of a failure.
        blocked: set[str] = set()

        for node_id in TopologicalSorter(graph).static_order():
            node = self.workflow.nodes[node_id]
            node_state = state.nodeState[node_id]

            # A failure always stops what depends on it, even at a join.
            if graph[node_id] & blocked:
                blocked.add(node_id)
                node_state.status = NodeStatus.SKIPPED
                node_state.skip_reason = "an upstream node failed"
                continue

            in_edges = [e for e in self.workflow.edges if e.target_node == node_id]
            live = [e for e in in_edges if self._is_live(state, e)]
            if self._should_skip(state, node_id, in_edges, live, configs[node_id]):
                node_state.status = NodeStatus.SKIPPED
                node_state.skip_reason = "a branch was not taken"
                continue

            node_state.status = NodeStatus.RUNNING
            try:
                input_data, output_data = self.node_managers[node.type].run(
                    state, live, configs[node_id]
                )
            except Exception as exc:
                node_state.status = NodeStatus.FAILED
                node_state.error = f"{type(exc).__name__}: {exc}"
                blocked.add(node_id)
                continue

            self._store(node_state.inputPortState, input_data)
            self._store(node_state.outputPortState, output_data)
            node_state.status = NodeStatus.DONE
        return state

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
