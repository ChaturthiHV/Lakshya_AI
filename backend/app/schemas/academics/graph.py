from pydantic import BaseModel, ConfigDict, Field


class GraphNode(BaseModel):
    id: str
    label: str
    type: str  # subject | skill | goal
    level: int | None = None
    locked: bool = False


class GraphEdge(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_: str = Field(alias="from")
    to: str


class GraphOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    nodes: list[GraphNode]
    edges: list[GraphEdge]
