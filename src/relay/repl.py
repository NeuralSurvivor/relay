"""The interactive build loop."""

import json
import re

from relay.builder import Builder
from relay.graph import draw
from relay.nodes import NODE_REGISTRY
from relay.runner import parse_inputs, run_workflow
from relay.store import WorkflowStore
from relay.validation import verify

HELP = """\
  types [type]                  list node types, or the ports of one type
  add <id> <type> [name]        add a node
  remove <id>                   remove a node and its edges
  set <id> <port> <value>       set a param (JSON for objects and lists)
  unset <id> <port>             reset a param
  connect <id.port> <id.port>   connect an output to an input
  disconnect <id.port> <id.port>
  show                          print the workflow
  graph                         draw the workflow with its ports
  validate                      check the workflow
  run [json]                    try it, e.g. run {"x": 2}
  help                          show this help
  exit                          leave the builder (changes are already saved)"""

_NODE_ID = re.compile(r"[A-Za-z0-9_-]+")


class BuildShell:
    def __init__(self, store: WorkflowStore, name: str):
        self.store = store
        self.workflow = store.get(name)
        if self.workflow is None:
            raise ValueError(f"Workflow {name!r} does not exist")
        self.builder = Builder(self.workflow)

    def run(self):
        print(f"Building {self.workflow.name!r}. Type 'help' for commands.")
        while True:
            try:
                line = input(f"{self.workflow.name}> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if line in ("exit", "quit"):
                break
            if line:
                try:
                    self.handle(line)
                except Exception as exc:  # a bad command must not end the loop
                    print(f"Error: {exc}")

    def handle(self, line: str):
        command, _, rest = line.partition(" ")
        rest = rest.strip()
        args = rest.split()

        match command:
            case "help":
                print(HELP)
            case "types":
                self._types(args)
            case "show":
                self._show()
            case "graph":
                print(draw(self.workflow))
            case "validate":
                print("\n".join(verify(self.workflow)) or "Workflow is valid")
            case "run":
                run_workflow(self.workflow, parse_inputs(rest or None))
            case "add" if len(args) >= 2:
                node_id, type_, *name = args
                if not _NODE_ID.fullmatch(node_id):
                    print("A node id may only contain letters, digits, _ and -")
                    return
                self._apply(
                    self.builder.add_node(node_id, type_, " ".join(name) or None)
                )
            case "remove" if len(args) == 1:
                self._apply(self.builder.remove_node(args[0]))
            case "set" if len(args) >= 3:
                # Keep the value exactly as typed: JSON has spaces and quotes.
                node_id, port, value = rest.split(maxsplit=2)
                self._apply(self.builder.add_param(node_id, port, value))
            case "unset" if len(args) == 2:
                self._apply(self.builder.remove_param(*args))
            case "connect" | "disconnect" if len(args) == 2:
                source, target = (arg.partition(".") for arg in args)
                if not (source[2] and target[2]):
                    print("Write each end as <node id>.<port>")
                    return
                method = (
                    self.builder.add_edge
                    if command == "connect"
                    else self.builder.remove_edge
                )
                self._apply(method(source[0], source[2], target[0], target[2]))
            case "add" | "remove" | "set" | "unset" | "connect" | "disconnect":
                print(f"Wrong number of arguments for {command!r}. Type 'help'.")
            case _:
                print(f"Unknown command {command!r}. Type 'help'.")

    def _apply(self, errors: list[str]):
        if errors:
            for error in errors:
                print(f"Error: {error}")
            return
        self.store.save(self.workflow)
        print("OK")

    def _types(self, args: list[str]):
        if not args:
            print(", ".join(NODE_REGISTRY))
            return
        node_def = NODE_REGISTRY.get(args[0])
        if node_def is None:
            print(f"Unknown type {args[0]!r}")
            return
        print("inputs:")
        for port in node_def.input_ports:
            notes = " required" if port.required else ""
            if port.default_value is not None:
                notes += f" default={json.dumps(port.default_value)}"
            print(f"  {port.name}: {port.type}{notes}")
        print("outputs:")
        for port in node_def.output_ports:
            print(f"  {port.name}: {port.type}")

    def _show(self):
        print("nodes:")
        for node in self.workflow.nodes.values():
            label = f" ({node.name})" if node.name != node.id else ""
            config = json.dumps(node.config, ensure_ascii=False)
            print(f"  {node.id}{label} [{node.type}] {config}")
        print("edges:")
        for e in self.workflow.edges:
            print(
                f"  {e.source_node}.{e.source_port} -> "
                f"{e.target_node}.{e.target_port}"
            )
