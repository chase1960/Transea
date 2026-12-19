"""Shared request types for platform endpoints."""
from typing import Annotated, Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from .catalog import COMPANIES

Market = Literal["US", "DE", "GB"]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


def owner_company(company: str):
    if company not in COMPANIES:
        raise HTTPException(404, "企业不存在")
    return company


Company = Annotated[str, Depends(owner_company)]
