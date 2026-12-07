from __future__ import annotations

from typing import Any

from pydantic import BaseModel


def to_serializable_dict(model: BaseModel) -> dict[str, Any]:
    if hasattr(model, "tojson"):
        return model.tojson()
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()
