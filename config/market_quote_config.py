from pydantic_settings import BaseSettings, SettingsConfigDict


class MarketQuoteSettings(BaseSettings):
    """Settings for Upstox Market Quote V3 APIs."""

    UPSTOX_MARKET_QUOTE_FULL_URL: str
    UPSTOX_MARKET_QUOTE_OHLC_URL: str
    UPSTOX_MARKET_QUOTE_LTP_URL: str
    UPSTOX_MARKET_QUOTE_OPTION_GREEK_URL: str

    # Option Chain APIs.
    UPSTOX_OPTION_CONTRACT_URL: str
    UPSTOX_OPTION_CHAIN_URL: str

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


market_quote_settings = MarketQuoteSettings()
