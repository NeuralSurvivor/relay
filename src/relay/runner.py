"""Validate, execute and print a workflow. Shared by the CLI and the build loop."""

import json

from relay.constant import NodeStatus
from relay.managers import WorkflowManager
from relay.models.workflow import Workflow
from relay.utils import parse_value
from relay.validation import verify


def run_workflow(workflow: Workflow, inputs: dict) -> bool:
    """Run and print the result. True if no node failed."""
    errors = verify(workflow)
    if errors:
        print("Workflow is not ready to run:")
        for error in errors:
            print(f"  - {error}")
        return False

    for node in workflow.nodes.values():
        if node.type == "start":
            for name in node.config.get("params") or []:
                if name not in inputs:
                    print(f"Warning: no input given for {name!r}, it will be null")

    state = WorkflowManager(workflow).run(inputs)

    ok = True
    for node_id, node in state.nodeState.items():
        print(f"{node_id} [{node.type}]: {node.status.value}")
        if node.skip_reason:
            print(f"    reason: {node.skip_reason}")
        if node.status == NodeStatus.FAILED:
            ok = False
            print(f"    error: {node.error}")
        if node.status == NodeStatus.DONE:
            for port in node.outputPortState.values():
                value = json.dumps(port.value, default=str, ensure_ascii=False)
                print(f"    {port.id} = {value}")
    return ok


def parse_inputs(json_text: str | None, pairs: list[str] | None = None) -> dict:
    """Build the start payload from a JSON object and/or key=value pairs."""
    inputs = parse_value(json_text, "object") if json_text else {}
    for pair in pairs or []:
        key, sep, raw = pair.partition("=")
        if not sep or not key:
            raise ValueError(f"expected key=value, got {pair!r}")
        inputs[key] = parse_value(raw, "any")
    return inputs
