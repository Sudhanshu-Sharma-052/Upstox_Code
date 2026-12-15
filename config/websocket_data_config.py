from pydantic_settings import BaseSettings, SettingsConfigDict


class WebsocketDataSettings(BaseSettings):

    UPSTOX_MARKET_DATA_AUTHORIZE_URL: str
    UPSTOX_PORTFOLIO_STREAM_AUTHORIZE_URL: str

    UPSTOX_PORTFOLIO_STREAM_URL: str
    UPSTOX_PORTFOLIO_STREAM_AUTHORIZE_URL: str

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


websocket_data_settings = WebsocketDataSettings()
