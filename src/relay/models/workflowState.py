from typing import Any

from pydantic import BaseModel

from relay.constant import NodeStatus


class PortState(BaseModel):
    id: str
    type: str
    value: Any
    fromEdge: bool = False


class NodeState(BaseModel):
    id: str
    statues: NodeStatus = NodeStatus.PENDING
    inputPortState: dict[str, PortState]
    outputPortState: dict[str, PortState]


class WorkflowState(BaseModel):
    id: str
    runid: str
    nodeState: dict[str, NodeState]
