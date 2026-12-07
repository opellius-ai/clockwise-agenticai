from app.models.base import PayloadModel


class HealthStatus(PayloadModel):
    status: str
