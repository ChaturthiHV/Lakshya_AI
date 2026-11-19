from pydantic import BaseModel


class DashboardOut(BaseModel):
    today: dict
    risk: dict
    attendance_alerts: list[dict]
    progress: dict
