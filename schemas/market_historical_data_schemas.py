from calendar import monthrange
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator


HistoricalCandleUnit = Literal[
    "minutes",
    "hours",
    "days",
    "weeks",
    "months",
]

IntradayCandleUnit = Literal["minutes", "hours", "days"]

# Expired Instruments API candle intervals.
ExpiredHistoricalCandleInterval = Literal[
    "1minute",
    "3minute",
    "5minute",
    "15minute",
    "30minute",
    "day",
]


class HistoricalCandleQuery(BaseModel):
    """Query parameters accepted by the Historical Candle Data V3 API."""

    instrument_key: str = Field(
        min_length=1,
        description="Upstox instrument key, for example NSE_EQ|INE848E01016.",
    )
    unit: HistoricalCandleUnit
    interval: int = Field(ge=1)
    to_date: date
    from_date: date | None = None

    @model_validator(mode="after")
    def validate_historical_candle_request(self):
        _validate_interval(self.unit, self.interval)

        if self.from_date and self.from_date > self.to_date:
            raise ValueError("from_date cannot be later than to_date.")

        history_start_date = (
            date(2022, 1, 1)
            if self.unit in {"minutes", "hours"}
            else date(2000, 1, 1)
        )

        if self.to_date < history_start_date or (
            self.from_date and self.from_date < history_start_date
        ):
            raise ValueError(
                f"{self.unit} candles are available from "
                f"{history_start_date.isoformat()}."
            )

        if self.from_date:
            maximum_months = _maximum_history_months(
                self.unit,
                self.interval,
            )

            if maximum_months is not None:
                earliest_allowed_date = _subtract_months(
                    self.to_date,
                    maximum_months,
                )

                if self.from_date < earliest_allowed_date:
                    raise ValueError(
                        "The selected date range exceeds the Upstox "
                        f"{_history_limit_label(maximum_months)} retrieval "
                        "limit for this unit and interval."
                    )

        return self


class IntradayCandleQuery(BaseModel):
    """Query parameters accepted by the Intraday Candle Data V3 API."""

    instrument_key: str = Field(
        min_length=1,
        description="Upstox instrument key, for example NSE_EQ|INE848E01016.",
    )
    unit: IntradayCandleUnit
    interval: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_intraday_candle_request(self):
        _validate_interval(self.unit, self.interval)
        return self


# Expired Instruments API request schemas.
class ExpiriesQuery(BaseModel):
    """Query parameters for expired-instrument expiry dates."""

    instrument_key: str = Field(
        min_length=1,
        description="Underlying instrument key, for example NSE_INDEX|Nifty 50.",
    )


class ExpiredContractQuery(ExpiriesQuery):
    """Query parameters for expired option and future contracts."""

    expiry_date: date


class ExpiredHistoricalCandleQuery(BaseModel):
    """Query parameters for expired contract historical candles."""

    expired_instrument_key: str = Field(
        min_length=1,
        description="Expired instrument key returned by the expired contract API.",
    )
    interval: ExpiredHistoricalCandleInterval
    to_date: date
    from_date: date

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.from_date > self.to_date:
            raise ValueError("from_date cannot be later than to_date.")

        return self


def _validate_interval(unit: str, interval: int) -> None:
    if unit == "minutes" and not 1 <= interval <= 300:
        raise ValueError("interval must be between 1 and 300 for minutes.")

    if unit == "hours" and not 1 <= interval <= 5:
        raise ValueError("interval must be between 1 and 5 for hours.")

    if unit in {"days", "weeks", "months"} and interval != 1:
        raise ValueError(
            "interval must be 1 for days, weeks, and months."
        )


def _maximum_history_months(
    unit: HistoricalCandleUnit,
    interval: int,
) -> int | None:
    if unit == "minutes":
        return 1 if interval <= 15 else 3

    if unit == "hours":
        return 3

    if unit == "days":
        return 120

    return None


def _history_limit_label(months: int) -> str:
    if months == 1:
        return "one-month"

    if months == 3:
        return "one-quarter"

    if months == 120:
        return "one-decade"

    return f"{months}-month"


def _subtract_months(value: date, months: int) -> date:
    month_index = value.year * 12 + value.month - 1 - months
    year, month_zero_index = divmod(month_index, 12)
    month = month_zero_index + 1

    return date(
        year,
        month,
        min(value.day, monthrange(year, month)[1]),
    )
