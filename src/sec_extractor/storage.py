"""PyArrow/Parquet writer and DuckDB analytics interface."""

from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from loguru import logger

from .config import settings
from .schemas import AuditRecord, CustomerConcentration, DebtFacility, FilingMetadata


class Storage:
    """Partitioned Parquet storage with DuckDB query helper."""

    def __init__(self) -> None:
        self.output_dir = settings.output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.output_dir / "filings.duckdb"
        self.con = duckdb.connect(str(self.db_path))
        self._ensure_tables()

    def _ensure_tables(self) -> None:
        self.con.execute("""
            CREATE TABLE IF NOT EXISTS debt_facilities (
                cik VARCHAR,
                ticker VARCHAR,
                accession_number VARCHAR,
                filing_date DATE,
                period_end_date DATE,
                facility_name VARCHAR,
                principal_amount DOUBLE,
                currency VARCHAR,
                interest_rate VARCHAR,
                maturity_date DATE,
                covenants VARCHAR,
                verbatim_quote VARCHAR,
                verification_status VARCHAR,
                extracted_at TIMESTAMP
            )
        """)
        self.con.execute("""
            CREATE TABLE IF NOT EXISTS customer_concentration (
                cik VARCHAR,
                ticker VARCHAR,
                accession_number VARCHAR,
                filing_date DATE,
                period_end_date DATE,
                customer_name VARCHAR,
                revenue_percentage DOUBLE,
                is_named BOOLEAN,
                verbatim_quote VARCHAR,
                verification_status VARCHAR,
                extracted_at TIMESTAMP
            )
        """)
        self.con.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                extraction_id VARCHAR,
                cik VARCHAR,
                accession_number VARCHAR,
                verification_status VARCHAR,
                retry_count INTEGER,
                failure_reasons VARCHAR,
                xbrl_gap_pct DOUBLE,
                created_at TIMESTAMP
            )
        """)

    def write_debt(
        self,
        metadata: FilingMetadata,
        facilities: list[DebtFacility],
        status: str,
    ) -> None:
        if not facilities:
            return
        records = []
        for f in facilities:
            records.append({
                "cik": metadata.cik,
                "ticker": metadata.ticker,
                "accession_number": metadata.accession_number,
                "filing_date": metadata.filing_date,
                "period_end_date": metadata.period_end_date,
                "facility_name": f.facility_name,
                "principal_amount": f.principal_amount,
                "currency": f.currency,
                "interest_rate": f.interest_rate,
                "maturity_date": f.maturity_date,
                "covenants": f.covenants,
                "verbatim_quote": f.verbatim_quote,
                "verification_status": status,
                "extracted_at": datetime.utcnow(),
            })
        table = pa.Table.from_pylist(records)
        # Partition by year
        year = metadata.filing_date.year
        path = self.output_dir / "debt" / f"year={year}" / f"{metadata.accession_number}.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, path)
        # Also insert into DuckDB
        self.con.execute("INSERT INTO debt_facilities SELECT * FROM table", {"table": table})
        logger.info(f"Wrote {len(records)} debt facilities to {path}")

    def write_customers(
        self,
        metadata: FilingMetadata,
        customers: list[CustomerConcentration],
        status: str,
    ) -> None:
        if not customers:
            return
        records = []
        for c in customers:
            records.append({
                "cik": metadata.cik,
                "ticker": metadata.ticker,
                "accession_number": metadata.accession_number,
                "filing_date": metadata.filing_date,
                "period_end_date": metadata.period_end_date,
                "customer_name": c.customer_name,
                "revenue_percentage": c.revenue_percentage,
                "is_named": c.is_named,
                "verbatim_quote": c.verbatim_quote,
                "verification_status": status,
                "extracted_at": datetime.utcnow(),
            })
        table = pa.Table.from_pylist(records)
        year = metadata.filing_date.year
        path = self.output_dir / "customers" / f"year={year}" / f"{metadata.accession_number}.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, path)
        self.con.execute("INSERT INTO customer_concentration SELECT * FROM table", {"table": table})
        logger.info(f"Wrote {len(records)} customer records")

    def write_audit(self, record: AuditRecord) -> None:
        self.con.execute("""
            INSERT INTO audit_log VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            record.extraction_id,
            record.cik,
            record.accession_number,
            record.verification_status.value,
            record.retry_count,
            "; ".join(record.failure_reasons),
            record.xbrl_reconciliation_gap_pct,
            record.created_at,
        ])

    def query(self, sql: str) -> Any:
        return self.con.execute(sql).df()

    def close(self) -> None:
        self.con.close()
