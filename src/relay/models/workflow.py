from typing import Any

from pydantic import BaseModel, Field


class Port(BaseModel):
    name: str
    type: str
    required: bool = False
    default_value: Any = None


class Node(BaseModel):
    id: str
    name: str
    type: str
    config: dict[str, Any] = Field(default_factory=dict)
    input_ports: list[Port] = Field(default_factory=list)
    output_ports: list[Port] = Field(default_factory=list)


class Edge(BaseModel):
    id: str
    source_node: str
    source_port: str
    target_node: str
    target_port: str


class Workflow(BaseModel):
    id: str
    name: str
    description: str = ""
    nodes: list[Node]
    edges: list[Edge] = Field(default_factory=list)
