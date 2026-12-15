from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


PortfolioValue = float | int | str | None


class PortfolioPositionSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    exchange: str | None = None
    multiplier: PortfolioValue = None
    value: PortfolioValue = None
    pnl: PortfolioValue = None
    product: str | None = None
    instrument_token: str | None = None
    average_price: PortfolioValue = None
    buy_value: PortfolioValue = None
    overnight_quantity: int | None = None
    day_buy_value: PortfolioValue = None
    day_buy_price: PortfolioValue = None
    overnight_buy_amount: PortfolioValue = None
    overnight_buy_quantity: int | None = None
    day_buy_quantity: int | None = None
    day_sell_value: PortfolioValue = None
    day_sell_price: PortfolioValue = None
    overnight_sell_amount: PortfolioValue = None
    overnight_sell_quantity: int | None = None
    day_sell_quantity: int | None = None
    quantity: int | None = None
    last_price: PortfolioValue = None
    unrealised: PortfolioValue = None
    realised: PortfolioValue = None
    sell_value: PortfolioValue = None
    trading_symbol: str | None = None
    tradingsymbol: str | None = None
    close_price: PortfolioValue = None
    buy_price: PortfolioValue = None
    sell_price: PortfolioValue = None


class PortfolioPositionsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    data: list[PortfolioPositionSchema]


class PortfolioHoldingSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    isin: str | None = None
    cnc_used_quantity: int | None = None
    collateral_type: str | None = None
    company_name: str | None = None
    haircut: PortfolioValue = None
    product: str | None = None
    quantity: int | None = None
    trading_symbol: str | None = None
    tradingsymbol: str | None = None
    last_price: PortfolioValue = None
    close_price: PortfolioValue = None
    pnl: PortfolioValue = None
    day_change: PortfolioValue = None
    day_change_percentage: PortfolioValue = None
    instrument_token: str | None = None
    average_price: PortfolioValue = None
    collateral_quantity: int | None = None
    collateral_update_quantity: int | None = None
    t1_quantity: int | None = None
    exchange: str | None = None


class PortfolioHoldingsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    data: list[PortfolioHoldingSchema]


class ConvertPositionRequestSchema(BaseModel):
    instrument_token: str = Field(
        min_length=1,
        pattern=(
            r"^(?:NSE_EQ|NSE_FO|NCD_FO|BSE_EQ|BSE_FO|BCD_FO|MCX_FO|"
            r"NSE_COM|NSE_INDEX|BSE_INDEX|MCX_INDEX)\|[\w ]+$"
        ),
    )
    new_product: Literal["I", "D"]
    old_product: Literal["I", "D"]
    transaction_type: Literal["BUY", "SELL"]
    quantity: int = Field(gt=0)


class ConvertPositionResponseDataSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str


class ConvertPositionResponseSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    data: ConvertPositionResponseDataSchema


# Mutual Funds
MutualFundValue = float | int | str | None


class MutualFundOrderSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    instrument_key: str | None = None
    status: str | None = None
    status_message: str | None = None
    folio: str | None = None
    fund: str | None = None
    amount: MutualFundValue = None
    quantity: MutualFundValue = None
    price: MutualFundValue = None
    order_id: str | None = None
    exchange_order_id: str | None = None
    order_timestamp: str | None = None
    exchange_timestamp: str | None = None
    transaction_type: str | None = None
    last_price: MutualFundValue = None
    average_price: MutualFundValue = None
    settlement_id: str | None = None
    variety: str | None = None
    purchase_type: str | None = None
    last_price_date: str | None = None


class MutualFundPageSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    page_number: int | None = None
    total_pages: int | None = None
    records: int | None = None
    total_records: int | None = None


class MutualFundMetaDataSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    page: MutualFundPageSchema | None = None


class MutualFundOrdersResponseSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    data: list[MutualFundOrderSchema]
    meta_data: MutualFundMetaDataSchema | None = None


class MutualFundOrderDetailsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    data: MutualFundOrderSchema


class MutualFundSIPSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    instrument_key: str | None = None
    fund: str | None = None
    dividend_type: str | None = None
    status: str | None = None
    created: str | None = None
    frequency: str | None = None
    instalments: int | None = None
    sip_id: str | None = None
    transaction_type: str | None = None
    next_instalment: str | None = None
    instalment_amount: MutualFundValue = None
    last_instalment: str | None = None
    pending_instalments: int | None = None
    instalment_day: int | None = None
    trigger_price: MutualFundValue = None
    sip_type: str | None = None
    completed_instalments: int | None = None


class MutualFundSIPsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    data: list[MutualFundSIPSchema]
    meta_data: MutualFundMetaDataSchema | None = None


class MutualFundHoldingSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    instrument_key: str | None = None
    folio: str | None = None
    fund: str | None = None
    pnl: MutualFundValue = None
    quantity: MutualFundValue = None
    average_price: MutualFundValue = None
    last_price: MutualFundValue = None
    last_price_date: str | None = None
    pledged_quantity: MutualFundValue = None


class MutualFundHoldingsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    data: list[MutualFundHoldingSchema]


# Trade Profit and Loss
class TradeProfitLossMetadataDataSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    trades_count: int
    page_size_limit: int


class TradeProfitLossMetadataResponseSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    data: TradeProfitLossMetadataDataSchema


class TradeProfitLossTradeSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    quantity: PortfolioValue = None
    isin: str | None = None
    scrip_name: str | None = None
    trade_type: str | None = None
    buy_date: str | None = None
    buy_average: PortfolioValue = None
    sell_date: str | None = None
    sell_average: PortfolioValue = None
    buy_amount: PortfolioValue = None
    sell_amount: PortfolioValue = None


class TradeProfitLossPageSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    page_number: int | None = None
    page_size: int | None = None


class TradeProfitLossReportMetadataSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    page: TradeProfitLossPageSchema | None = None


class TradeProfitLossReportResponseSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    data: list[TradeProfitLossTradeSchema]
    metadata: TradeProfitLossReportMetadataSchema | None = None


class TradeProfitLossTaxesSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    gst: PortfolioValue = None
    stt: PortfolioValue = None
    stamp_duty: PortfolioValue = None


class TradeProfitLossOtherChargesSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    transaction: PortfolioValue = None
    clearing: PortfolioValue = None
    ipft: PortfolioValue = None
    others: PortfolioValue = None
    sebi_turnover: PortfolioValue = None
    demat_transaction: PortfolioValue = None


class TradeProfitLossChargesBreakdownSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    total: PortfolioValue = None
    brokerage: PortfolioValue = None
    taxes: TradeProfitLossTaxesSchema | None = None
    charges: TradeProfitLossOtherChargesSchema | None = None


class TradeProfitLossChargesDataSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    charges_breakdown: TradeProfitLossChargesBreakdownSchema


class TradeProfitLossChargesResponseSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    data: TradeProfitLossChargesDataSchema
