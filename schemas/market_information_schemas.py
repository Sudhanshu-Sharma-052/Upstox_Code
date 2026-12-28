from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SmartlistAssetType = Literal["INDEX", "STOCK", "COMMODITY"]
SmartlistCategory = Literal[
    "TOP_TRADED",
    "MOST_ACTIVE",
    "OI_GAINERS",
    "OI_LOSERS",
    "PRICE_GAINERS",
    "PRICE_LOSERS",
    "IV_GAINERS",
    "IV_LOSERS",
    "UNDER_5000",
    "UNDER_10000",
    "PREMIUM",
    "DISCOUNT",
]
InstitutionalInterval = Literal["1D", "1M"]
OptionExpiry = Literal[
    "current_week",
    "next_week",
    "far_week",
    "current_month",
    "next_month",
    "far_month",
]


class SmartlistRequest(BaseModel):
    """Common request fields for Options and Futures Smartlists."""

    asset_type: SmartlistAssetType
    category: SmartlistCategory
    page_number: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=50)


class OptionsSmartlistRequest(SmartlistRequest):
    """Request fields for the Options Smartlist API."""

    @model_validator(mode="after")
    def validate_category(self):
        commodity_categories = {
            "TOP_TRADED",
            "MOST_ACTIVE",
            "OI_GAINERS",
            "OI_LOSERS",
        }
        index_stock_categories = commodity_categories | {
            "PRICE_GAINERS",
            "PRICE_LOSERS",
            "IV_GAINERS",
            "IV_LOSERS",
            "UNDER_5000",
            "UNDER_10000",
        }
        allowed_categories = (
            commodity_categories
            if self.asset_type == "COMMODITY"
            else index_stock_categories
        )

        if self.category not in allowed_categories:
            raise ValueError(
                f"{self.category} is not available for {self.asset_type}."
            )

        return self


class FuturesSmartlistRequest(SmartlistRequest):
    """Request fields for the Futures Smartlist API."""

    @model_validator(mode="after")
    def validate_category(self):
        commodity_categories = {
            "TOP_TRADED",
            "MOST_ACTIVE",
            "OI_GAINERS",
            "OI_LOSERS",
        }
        index_stock_categories = commodity_categories | {
            "PRICE_GAINERS",
            "PRICE_LOSERS",
            "PREMIUM",
            "DISCOUNT",
        }
        allowed_categories = (
            commodity_categories
            if self.asset_type == "COMMODITY"
            else index_stock_categories
        )

        if self.category not in allowed_categories:
            raise ValueError(
                f"{self.category} is not available for {self.asset_type}."
            )

        return self


class MTFSmartlistRequest(BaseModel):
    """Request fields for the MTF Smartlist API."""

    page_number: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=50)


class InstitutionalActivityRequest(BaseModel):
    """Request fields for FII and DII activity APIs."""

    model_config = ConfigDict(populate_by_name=True)

    data_type: str = Field(min_length=1)
    interval: InstitutionalInterval
    from_date: date | None = Field(default=None, alias="from")

    @field_validator("data_type")
    @classmethod
    def validate_data_types(cls, value: str) -> str:
        allowed_data_types = {
            "NSE_FO|INDEX_FUTURES",
            "NSE_FO|STOCK_FUTURES",
            "NSE_FO|INDEX_OPTIONS",
            "NSE_FO|STOCK_OPTIONS",
            "NSE_EQ|CASH",
        }
        data_types = list(
            dict.fromkeys(
                item.strip()
                for item in value.split(",")
                if item.strip()
            )
        )

        if not data_types or any(
            item not in allowed_data_types for item in data_types
        ):
            raise ValueError("One or more data_type values are not supported.")

        return ",".join(data_types)

    @property
    def data_types(self) -> list[str]:
        return self.data_type.split(",")


class DIIActivityRequest(BaseModel):
    """Request fields for DII activity data."""

    model_config = ConfigDict(populate_by_name=True)

    interval: InstitutionalInterval
    from_date: date | None = Field(default=None, alias="from")


class OptionMarketRequest(BaseModel):
    """Common request fields for option-market analytics APIs."""

    model_config = ConfigDict(populate_by_name=True)

    instrument_key: str = Field(min_length=1)
    expiry: date | OptionExpiry
    data_date: date = Field(alias="date")

    @field_validator("instrument_key")
    @classmethod
    def validate_instrument_key(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("instrument_key is required.")

        return value


class ChangeOIRequest(OptionMarketRequest):
    """Request fields for Change in OI data."""

    interval: int = Field(ge=1)


class BucketOptionMarketRequest(OptionMarketRequest):
    """Request fields for Max Pain and PCR APIs."""

    bucket_interval: int = Field(ge=1)


class MarketHolidayRequest(BaseModel):
    """Optional date filter for Market Holidays."""

    data_date: date | None = Field(default=None, alias="date")


class MarketTimingRequest(BaseModel):
    """Request fields for Market Timings."""

    data_date: date


class MarketStatusRequest(BaseModel):
    """Request fields for Exchange Status."""

    exchange: str = Field(min_length=1)

    @field_validator("exchange")
    @classmethod
    def normalize_exchange(cls, value: str) -> str:
        return value.strip().upper()
