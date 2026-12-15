from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database.dependencies import get_db
from schemas.portfolio_schemas import (
    ConvertPositionRequestSchema,
    ConvertPositionResponseSchema,
    MutualFundHoldingsResponseSchema,
    MutualFundOrderDetailsResponseSchema,
    MutualFundOrdersResponseSchema,
    MutualFundSIPsResponseSchema,
    PortfolioHoldingsResponseSchema,
    PortfolioPositionsResponseSchema,
    TradeProfitLossChargesResponseSchema,
    TradeProfitLossMetadataResponseSchema,
    TradeProfitLossReportResponseSchema,
)
from services.portfolio_service import PortfolioService


router = APIRouter(
    prefix="/api/upstox/portfolio",
    tags=["Portfolio"],
)


@router.get(
    "/positions/{upstox_user_id}",
    response_model=PortfolioPositionsResponseSchema,
    response_model_exclude_unset=True,
)
async def get_positions(
    upstox_user_id: str,
    db: Session = Depends(get_db),
):
    return await PortfolioService.get_positions(
        upstox_user_id=upstox_user_id,
        db=db,
    )


@router.get(
    "/mtf-positions/{upstox_user_id}",
    response_model=PortfolioPositionsResponseSchema,
    response_model_exclude_unset=True,
)
async def get_mtf_positions(
    upstox_user_id: str,
    db: Session = Depends(get_db),
):
    return await PortfolioService.get_mtf_positions(
        upstox_user_id=upstox_user_id,
        db=db,
    )


@router.put(
    "/convert-position/{upstox_user_id}",
    response_model=ConvertPositionResponseSchema,
    response_model_exclude_unset=True,
)
async def convert_position(
    upstox_user_id: str,
    request: ConvertPositionRequestSchema,
    db: Session = Depends(get_db),
):
    return await PortfolioService.convert_position(
        upstox_user_id=upstox_user_id,
        request=request,
        db=db,
    )


@router.get(
    "/long-term-holdings/{upstox_user_id}",
    response_model=PortfolioHoldingsResponseSchema,
    response_model_exclude_unset=True,
)
async def get_long_term_holdings(
    upstox_user_id: str,
    db: Session = Depends(get_db),
):
    return await PortfolioService.get_long_term_holdings(
        upstox_user_id=upstox_user_id,
        db=db,
    )


# Mutual Funds
@router.get(
    "/mf/orders/{upstox_user_id}",
    response_model=MutualFundOrdersResponseSchema,
    response_model_exclude_unset=True,
)
async def get_mutual_fund_orders(
    upstox_user_id: str,
    status: Literal[
        "ALL", "ARCHIVED", "NEW", "PENDING", "OPEN", "INPROCESS", "COMPLETED",
        "PLACED", "REJECTED", "CREATED", "PAYMENT_PENDING", "FAILED", "CANCELLED",
        "VERIFIED",
    ] = Query(default="ALL"),
    transaction_type: Literal["BUY", "SELL", "ALL"] = Query(default="ALL"),
    page_number: int = Query(default=1, ge=1),
    records: int = Query(default=10, ge=1, le=30),
    db: Session = Depends(get_db),
):
    return await PortfolioService.get_mutual_fund_orders(
        upstox_user_id=upstox_user_id,
        db=db,
        status=status,
        transaction_type=transaction_type,
        page_number=page_number,
        records=records,
    )


@router.get(
    "/mf/orders/{upstox_user_id}/{order_id}",
    response_model=MutualFundOrderDetailsResponseSchema,
    response_model_exclude_unset=True,
)
async def get_mutual_fund_order_details(
    upstox_user_id: str,
    order_id: str,
    db: Session = Depends(get_db),
):
    return await PortfolioService.get_mutual_fund_order_details(
        upstox_user_id=upstox_user_id,
        order_id=order_id,
        db=db,
    )


@router.get(
    "/mf/sips/{upstox_user_id}",
    response_model=MutualFundSIPsResponseSchema,
    response_model_exclude_unset=True,
)
async def get_mutual_fund_sips(
    upstox_user_id: str,
    page_number: int = Query(default=1, ge=1),
    records: int = Query(default=10, ge=1, le=30),
    db: Session = Depends(get_db),
):
    return await PortfolioService.get_mutual_fund_sips(
        upstox_user_id=upstox_user_id,
        db=db,
        page_number=page_number,
        records=records,
    )


@router.get(
    "/mf/holdings/{upstox_user_id}",
    response_model=MutualFundHoldingsResponseSchema,
    response_model_exclude_unset=True,
)
async def get_mutual_fund_holdings(
    upstox_user_id: str,
    db: Session = Depends(get_db),
):
    return await PortfolioService.get_mutual_fund_holdings(
        upstox_user_id=upstox_user_id,
        db=db,
    )


# Trade Profit and Loss
@router.get(
    "/trade/profit-loss/metadata/{upstox_user_id}",
    response_model=TradeProfitLossMetadataResponseSchema,
    response_model_exclude_unset=True,
)
async def get_trade_profit_loss_metadata(
    upstox_user_id: str,
    segment: Literal["EQ", "FO", "COM", "CD"],
    financial_year: str = Query(pattern=r"^\d{4}$"),
    from_date: str | None = Query(default=None, pattern=r"^\d{2}-\d{2}-\d{4}$"),
    to_date: str | None = Query(default=None, pattern=r"^\d{2}-\d{2}-\d{4}$"),
    db: Session = Depends(get_db),
):
    return await PortfolioService.get_trade_profit_loss_metadata(
        upstox_user_id=upstox_user_id,
        db=db,
        from_date=from_date,
        to_date=to_date,
        segment=segment,
        financial_year=financial_year,
    )


@router.get(
    "/trade/profit-loss/data/{upstox_user_id}",
    response_model=TradeProfitLossReportResponseSchema,
    response_model_exclude_unset=True,
)
async def get_trade_profit_loss_report(
    upstox_user_id: str,
    segment: Literal["EQ", "FO", "COM", "CD"],
    financial_year: str = Query(pattern=r"^\d{4}$"),
    page_number: int = Query(ge=1),
    page_size: int = Query(ge=1),
    from_date: str | None = Query(default=None, pattern=r"^\d{2}-\d{2}-\d{4}$"),
    to_date: str | None = Query(default=None, pattern=r"^\d{2}-\d{2}-\d{4}$"),
    db: Session = Depends(get_db),
):
    return await PortfolioService.get_trade_profit_loss_report(
        upstox_user_id=upstox_user_id,
        db=db,
        from_date=from_date,
        to_date=to_date,
        segment=segment,
        financial_year=financial_year,
        page_number=page_number,
        page_size=page_size,
    )


@router.get(
    "/trade/profit-loss/charges/{upstox_user_id}",
    response_model=TradeProfitLossChargesResponseSchema,
    response_model_exclude_unset=True,
)
async def get_trade_profit_loss_charges(
    upstox_user_id: str,
    segment: Literal["EQ", "FO", "COM", "CD"],
    financial_year: str = Query(pattern=r"^\d{4}$"),
    from_date: str | None = Query(default=None, pattern=r"^\d{2}-\d{2}-\d{4}$"),
    to_date: str | None = Query(default=None, pattern=r"^\d{2}-\d{2}-\d{4}$"),
    db: Session = Depends(get_db),
):
    return await PortfolioService.get_trade_profit_loss_charges(
        upstox_user_id=upstox_user_id,
        db=db,
        from_date=from_date,
        to_date=to_date,
        segment=segment,
        financial_year=financial_year,
    )
