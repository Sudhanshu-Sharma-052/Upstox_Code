from typing import Literal, Optional
from pydantic import BaseModel, Field


class IPOListQuerySchema(BaseModel):
    status: Literal["open", "closed", "listed", "upcoming"] = "open"

    issue_type: Optional[Literal["regular", "sme"]] = None

    page_number: int = Field(default=1, ge=1)

    records: int = Field(default=20, ge=1, le=30)


class IPOOrderListQuerySchema(BaseModel):
    page_number: int = Field(default=1, ge=1)
    records: int = Field(default=10, ge=1, le=30)


class IPOBidSchema(BaseModel):
    quantity: int = Field(gt=0)
    price: float = Field(gt=0)


class IPOApplyRequestSchema(BaseModel):
    id: str = Field(min_length=1)
    upi: str = Field(min_length=1)
    category: str = Field(min_length=1)
    bids: list[IPOBidSchema] = Field(min_length=1, max_length=3)
