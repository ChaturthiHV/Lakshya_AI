from pydantic import BaseModel


class ResourceOut(BaseModel):
    link_id: str
    title: str
    url: str
    link_type: str
    provider_or_channel: str
    level: str
    language: str
    duration_min: int | None = None
    module_no: int | None = None
    source_name: str = ""
    date_checked: str | None = None


class VtuLinkOut(BaseModel):
    title: str
    url: str
    resource_type: str
