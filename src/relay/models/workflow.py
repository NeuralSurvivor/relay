from typing import Any

from pydantic import BaseModel, Field


class Node(BaseModel):
    id: str
    name: str
    type: str
    config: dict[str, Any] = Field(default_factory=dict)


class Edge(BaseModel):
    id: str
    source_node: str
    source_port: str
    target_node: str
    target_port: str


class Workflow(BaseModel):
    id: str
    name: str
    description: str
    nodes: dict[str, Node] = Field(default_factory=dict)
    edges: list[Edge] = Field(default_factory=list)
