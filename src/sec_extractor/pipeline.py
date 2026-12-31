"""End-to-end CLI orchestrator."""

import uuid
from datetime import date
from typing import Optional

import typer
from loguru import logger

from .config import settings
from .extractor import Extractor
from .ingest import EdgarClient
from .parser import FilingParser
from .schemas import AuditRecord, FilingMetadata, VerificationStatus
from .storage import Storage
from .verifier import Verifier

app = typer.Typer(help="SEC EDGAR Verified Extractor CLI")


@app.command()
def run(
    ticker: str = typer.Option(..., help="Ticker symbol (e.g. AAPL)"),
    form: str = typer.Option("10-K", help="Form type: 10-K or 10-Q"),
    years: int = typer.Option(1, help="Number of recent years to process"),
    cik: Optional[str] = typer.Option(None, help="CIK if known (overrides ticker lookup)"),
) -> None:
    """Run the full extraction and verification pipeline for a company."""
    logger.info(f"Starting pipeline for {ticker} ({form})")

    client = EdgarClient()
    parser = FilingParser()
    extractor = Extractor()
    verifier = Verifier()
    storage = Storage()

    # In production: resolve ticker -> CIK via SEC company tickers JSON
    resolved_cik = cik or "0000320193"  # Apple default for demo
    logger.info(f"Using CIK {resolved_cik}")

    # Demo: process a synthetic metadata record
    # Real implementation would call client.get_company_filings and download HTML
    metadata = FilingMetadata(
        cik=resolved_cik,
        ticker=ticker,
        company_name="Demo Company",
        form_type=form,
        filing_date=date.today(),
        period_end_date=date(2024, 12, 31),
        accession_number="0000320193-24-000123",
    )

    # Placeholder section (in real run this comes from parser.extract_debt_section)
    demo_debt_text = """
    As of December 31, 2024, the Company had outstanding a $5.0 billion revolving credit facility 
    maturing in March 2029. Interest on the facility is SOFR + 1.25%. 
    Additionally, senior notes of $2.5 billion mature in 2030.
    """
    demo_customer_text = """
    One customer accounted for 18% of total revenue for the year ended December 31, 2024.
    """

    # Extract
    debt_facilities = extractor.extract_debt_facilities(demo_debt_text)
    customers = extractor.extract_customer_concentration(demo_customer_text)

    # XBRL check (placeholder)
    companyfacts = client.get_companyfacts(resolved_cik)
    total_debt = sum(f.principal_amount or 0 for f in debt_facilities)
    gap, ok = verifier.xbrl_cross_check(companyfacts, total_debt)

    status = VerificationStatus.VERIFIED_EXACT if debt_facilities else VerificationStatus.FAILED_AUDIT

    # Persist
    storage.write_debt(metadata, debt_facilities, status.value)
    storage.write_customers(metadata, customers, status.value)

    audit = AuditRecord(
        extraction_id=str(uuid.uuid4()),
        cik=resolved_cik,
        accession_number=metadata.accession_number,
        filing_date=metadata.filing_date,
        form_type=form,
        verification_status=status,
        xbrl_reconciliation_gap_pct=gap,
    )
    storage.write_audit(audit)

    logger.success(
        f"Pipeline complete. Extracted {len(debt_facilities)} debt facilities, "
        f"{len(customers)} customer risks. XBRL gap: {gap}%"
    )

    client.close()
    storage.close()


@app.command()
def query(sql: str = typer.Argument(..., help="DuckDB SQL query")) -> None:
    """Run an ad-hoc DuckDB query against the extracted dataset."""
    storage = Storage()
    result = storage.query(sql)
    print(result.to_string())
    storage.close()


if __name__ == "__main__":
    app()
