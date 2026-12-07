from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class PayloadModel(BaseModel):
    def tojson(self) -> dict[str, Any]:
        if hasattr(self, "model_dump"):
            return self.model_dump()
        return self.dict()

