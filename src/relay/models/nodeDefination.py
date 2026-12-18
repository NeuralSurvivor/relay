from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field


class Port(BaseModel):
    name: str
    type: str
    required: bool = False
    default_value: Any = None


class NodeDefination(BaseModel):
    type: str
    input_ports: list[Port] = Field(default_factory=list)
    output_ports: list[Port] = Field(default_factory=list)
    fn: Callable[[dict], dict]
