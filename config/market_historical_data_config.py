from pydantic_settings import BaseSettings, SettingsConfigDict


class MarketHistoricalDataSettings(BaseSettings):
    """Settings for Upstox Historical Candle Data V3 endpoints."""

    UPSTOX_HISTORICAL_CANDLE_URL: str
    UPSTOX_INTRADAY_CANDLE_URL: str

    # Expired Instruments API URLs.
    UPSTOX_EXPIRED_INSTRUMENT_EXPIRIES_URL: str
    UPSTOX_EXPIRED_OPTION_CONTRACT_URL: str
    UPSTOX_EXPIRED_FUTURE_CONTRACT_URL: str
    UPSTOX_EXPIRED_HISTORICAL_CANDLE_URL: str

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


market_historical_data_settings = MarketHistoricalDataSettings()
