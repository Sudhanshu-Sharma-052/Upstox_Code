from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Column, DateTime, Integer, JSON, String, UniqueConstraint

from database.base import Base


IST = ZoneInfo("Asia/Kolkata")


def current_ist_time():
    return datetime.now(IST).replace(tzinfo=None)


class MarketInformationRecord(Base):
    """One synchronized response record from a Market Information API."""

    __tablename__ = "market_information_record"

    __table_args__ = (
        UniqueConstraint(
            "upstox_user_id",
            "api_name",
            "scope_key",
            "record_key",
            name="uq_market_information_record_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    upstox_user_id = Column(String(100), nullable=False, index=True)
    api_name = Column(String(50), nullable=False, index=True)
    scope_key = Column(String(255), nullable=False)
    record_key = Column(String(255), nullable=False)
    payload = Column(JSON, nullable=False)
    response_metadata = Column("metadata", JSON, nullable=True)

    created_at = Column(DateTime, nullable=False, default=current_ist_time)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=current_ist_time,
        onupdate=current_ist_time,
    )
