from typing import Any

from pydantic import BaseModel

from relay.constant import NodeStatus


class PortState(BaseModel):
    id: str
    type: str
    value: Any


class NodeState(BaseModel):
    id: str
    type: str
    status: NodeStatus = NodeStatus.PENDING
    error: str | None = None
    skip_reason: str | None = None
    inputPortState: dict[str, PortState]
    outputPortState: dict[str, PortState]


class WorkflowState(BaseModel):
    id: str
    runid: str
    nodeState: dict[str, NodeState]
