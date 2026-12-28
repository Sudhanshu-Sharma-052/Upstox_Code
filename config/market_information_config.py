from pydantic_settings import BaseSettings, SettingsConfigDict


class MarketInformationSettings(BaseSettings):
    """Settings for Upstox Market Information APIs."""

    UPSTOX_MARKET_SMARTLIST_OPTIONS_URL: str
    UPSTOX_MARKET_SMARTLIST_FUTURES_URL: str
    UPSTOX_MARKET_SMARTLIST_MTF_URL: str
    UPSTOX_MARKET_FII_URL: str
    UPSTOX_MARKET_DII_URL: str
    UPSTOX_MARKET_OI_URL: str
    UPSTOX_MARKET_CHANGE_OI_URL: str
    UPSTOX_MARKET_MAX_PAIN_URL: str
    UPSTOX_MARKET_PCR_URL: str
    UPSTOX_MARKET_HOLIDAYS_URL: str
    UPSTOX_MARKET_TIMINGS_URL: str
    UPSTOX_MARKET_STATUS_URL: str

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


market_information_settings = MarketInformationSettings()
