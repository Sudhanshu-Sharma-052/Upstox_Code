from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database.dependencies import get_db
from schemas.ipo_orders_schemas import (
    IPOApplyRequestSchema,
    IPOListQuerySchema,
    IPOOrderListQuerySchema,
)
from services.ipo_orders_service import IPOOrdersService

router = APIRouter(
    prefix="/api/ipo",
    tags=["IPO Orders"],
)


@router.get("/list")
def get_ipos(
    upstox_user_id: str,
    query: IPOListQuerySchema = Depends(),
    db: Session = Depends(get_db),
):
    result = IPOOrdersService.get_ipos(
        upstox_user_id=upstox_user_id,
        db=db,
        status=query.status,
        issue_type=query.issue_type,
        page_number=query.page_number,
        records=query.records,
    )

    if result.get("status") == "error":
        raise HTTPException(
            status_code=401,
            detail=result,
        )

    if result.get("status") == "failed":
        raise HTTPException(
            status_code=result.get("upstox_http_status", 502),
            detail=result,
        )

    return result


def _return_ipo_result(result: dict):
    if result.get("status") == "error":
        raise HTTPException(
            status_code=502,
            detail=result,
        )

    if result.get("status") == "failed":
        status_code = result.get("upstox_http_status", 502)
        if status_code < 400:
            status_code = 502

        raise HTTPException(
            status_code=status_code,
            detail=result,
        )

    return result


@router.get("/details/{ipo_id}")
def get_ipo_details(
    ipo_id: str,
    upstox_user_id: str = Query(...),
    db: Session = Depends(get_db),
):
    result = IPOOrdersService.get_ipo_details(
        upstox_user_id=upstox_user_id,
        ipo_id=ipo_id,
        db=db,
    )
    return _return_ipo_result(result)


@router.post("/apply")
def apply_ipo(
    request: IPOApplyRequestSchema,
    upstox_user_id: str = Query(...),
    db: Session = Depends(get_db),
):
    result = IPOOrdersService.apply_ipo(
        upstox_user_id=upstox_user_id,
        request=request,
        db=db,
    )
    return _return_ipo_result(result)


@router.get("/orders")
def get_ipo_orders(
    upstox_user_id: str = Query(...),
    query: IPOOrderListQuerySchema = Depends(),
    db: Session = Depends(get_db),
):
    result = IPOOrdersService.get_ipo_orders(
        upstox_user_id=upstox_user_id,
        query=query,
        db=db,
    )
    return _return_ipo_result(result)


@router.get("/orders/{order_id}")
def get_ipo_order_details(
    order_id: str,
    upstox_user_id: str = Query(...),
    db: Session = Depends(get_db),
):
    result = IPOOrdersService.get_ipo_order_details(
        upstox_user_id=upstox_user_id,
        order_id=order_id,
        db=db,
    )
    return _return_ipo_result(result)


@router.delete("/orders/{order_id}")
def cancel_ipo_order(
    order_id: str,
    upstox_user_id: str = Query(...),
    db: Session = Depends(get_db),
):
    result = IPOOrdersService.cancel_ipo_order(
        upstox_user_id=upstox_user_id,
        order_id=order_id,
        db=db,
    )
    return _return_ipo_result(result)
