"""Strict Pydantic models for extracted disclosures and audit records."""

from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class VerificationStatus(str, Enum):
    VERIFIED_EXACT = "VERIFIED_EXACT"
    VERIFIED_FUZZY = "VERIFIED_FUZZY"
    FAILED_AUDIT = "FAILED_AUDIT"
    PENDING = "PENDING"


class DebtFacility(BaseModel):
    """Extracted debt facility from footnotes."""

    facility_name: str = Field(..., description="Name or description of the debt facility")
    principal_amount: float | None = Field(None, description="Principal outstanding in base currency units")
    currency: str = Field(default="USD", description="ISO currency code")
    interest_rate: str | None = Field(None, description="Interest rate or spread description (e.g. 'SOFR + 1.50%')")
    maturity_date: date | None = Field(None, description="Maturity or expiration date")
    covenants: str | None = Field(None, description="Key covenant summary if disclosed")
    verbatim_quote: str = Field(..., description="Exact substring from the filing supporting this extraction")
    source_section: str = Field(default="Debt Footnote")

    @field_validator("principal_amount")
    @classmethod
    def non_negative(cls, v: float | None) -> float | None:
        if v is not None and v < 0:
            raise ValueError("Principal amount cannot be negative")
        return v


class CustomerConcentration(BaseModel):
    """Extracted customer concentration risk."""

    customer_name: str | None = Field(None, description="Customer name if disclosed, else null for unnamed")
    revenue_percentage: float | None = Field(None, ge=0, le=100, description="Percentage of revenue")
    is_named: bool = Field(default=False)
    period_description: str | None = Field(None, description="Period the concentration applies to")
    verbatim_quote: str = Field(..., description="Exact substring from the filing")
    source_section: str = Field(default="Item 1A / Revenue Footnote")


class AuditRecord(BaseModel):
    """Audit trail for a single extraction attempt."""

    extraction_id: str
    cik: str
    accession_number: str
    filing_date: date
    acceptance_datetime: datetime | None = None
    period_end_date: date | None = None
    form_type: str
    verification_status: VerificationStatus = VerificationStatus.PENDING
    retry_count: int = 0
    failure_reasons: list[str] = Field(default_factory=list)
    xbrl_reconciliation_gap_pct: float | None = None
    extracted_payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class FilingMetadata(BaseModel):
    """Point-in-time filing metadata to prevent look-ahead bias."""

    cik: str
    ticker: str | None = None
    company_name: str
    form_type: str
    filing_date: date
    acceptance_datetime: datetime | None = None
    period_end_date: date | None = None
    accession_number: str
    primary_document: str | None = None
