from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator


OHLCQuoteInterval = Literal["1d", "I1", "I30"]
OptionChainExpiry = Literal[
    "current_week",
    "next_week",
    "far_week",
    "current_month",
    "next_month",
    "far_month",
]


class MarketQuoteRequest(BaseModel):
    """Common request fields for Market Quote V3 APIs."""

    instrument_key: str = Field(
        min_length=1,
        description="Comma-separated Upstox instrument keys.",
    )

    @field_validator("instrument_key")
    @classmethod
    def validate_instrument_keys(cls, value: str) -> str:
        instrument_keys = list(
            dict.fromkeys(
                key.strip()
                for key in value.split(",")
                if key.strip()
            )
        )

        if not instrument_keys:
            raise ValueError("At least one instrument_key is required.")

        return ",".join(instrument_keys)

    @property
    def instrument_keys(self) -> list[str]:
        return self.instrument_key.split(",")


class OHLCQuoteRequest(MarketQuoteRequest):
    """Request fields for the OHLC Quotes V3 API."""

    interval: OHLCQuoteInterval

    @field_validator("instrument_key")
    @classmethod
    def validate_ohlc_instrument_limit(cls, value: str) -> str:
        value = MarketQuoteRequest.validate_instrument_keys(value)

        if len(value.split(",")) > 500:
            raise ValueError("A maximum of 500 instrument keys is allowed.")

        return value


class FullMarketQuoteRequest(MarketQuoteRequest):
    """Request fields for the Full Market Quotes V3 API."""

    @field_validator("instrument_key")
    @classmethod
    def validate_full_quote_instrument_limit(cls, value: str) -> str:
        value = MarketQuoteRequest.validate_instrument_keys(value)

        if len(value.split(",")) > 500:
            raise ValueError("A maximum of 500 instrument keys is allowed.")

        return value


class LTPQuoteRequest(MarketQuoteRequest):
    """Request fields for the LTP Quotes V3 API."""

    @field_validator("instrument_key")
    @classmethod
    def validate_ltp_instrument_limit(cls, value: str) -> str:
        value = MarketQuoteRequest.validate_instrument_keys(value)

        if len(value.split(",")) > 500:
            raise ValueError("A maximum of 500 instrument keys is allowed.")

        return value


class OptionGreekQuoteRequest(MarketQuoteRequest):
    """Request fields for the Option Greek V3 API."""

    @field_validator("instrument_key")
    @classmethod
    def validate_option_greek_instrument_limit(cls, value: str) -> str:
        value = MarketQuoteRequest.validate_instrument_keys(value)

        if len(value.split(",")) > 50:
            raise ValueError("A maximum of 50 instrument keys is allowed.")

        return value


# Option Chain APIs request schemas.
class OptionContractsRequest(BaseModel):
    """Request fields for the Option Contracts API."""

    instrument_key: str = Field(
        min_length=1,
        description="Underlying Upstox instrument key.",
    )
    expiry_date: date | OptionChainExpiry | None = None

    @field_validator("instrument_key")
    @classmethod
    def validate_instrument_key(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("instrument_key is required.")

        return value


class OptionChainRequest(OptionContractsRequest):
    """Request fields for the Put/Call Option Chain API."""

    expiry_date: date | OptionChainExpiry
