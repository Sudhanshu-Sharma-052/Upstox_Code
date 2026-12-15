from pydantic_settings import BaseSettings, SettingsConfigDict


class PortfolioSettings(BaseSettings):
    UPSTOX_PORTFOLIO_POSITIONS_URL: str
    UPSTOX_PORTFOLIO_MTF_POSITIONS_URL: str
    UPSTOX_PORTFOLIO_CONVERT_POSITION_URL: str
    UPSTOX_PORTFOLIO_LONG_TERM_HOLDINGS_URL: str

    # Mutual Funds
    UPSTOX_MUTUAL_FUND_ORDERS_URL: str
    UPSTOX_MUTUAL_FUND_ORDER_DETAILS_URL: str
    UPSTOX_MUTUAL_FUND_SIPS_URL: str
    UPSTOX_MUTUAL_FUND_HOLDINGS_URL: str

    # Trade Profit and Loss
    UPSTOX_TRADE_PROFIT_LOSS_METADATA_URL: str
    UPSTOX_TRADE_PROFIT_LOSS_DATA_URL: str
    UPSTOX_TRADE_PROFIT_LOSS_CHARGES_URL: str

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


portfolio_settings = PortfolioSettings()
