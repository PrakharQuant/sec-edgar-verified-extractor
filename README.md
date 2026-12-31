# SEC EDGAR Verified Extractor

[![X (Twitter)](https://img.shields.io/badge/X-000000?style=for-the-badge&logo=x&logoColor=white)](https://x.com/PrakharQuant)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-0077B5?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/prakhar-gupta-5b7250372/)
[![Gmail](https://img.shields.io/badge/Gmail-D14836?style=for-the-badge&logo=gmail&logoColor=white)](mailto:bestofprakhar@gmail.com)

**Institutional-grade, zero-hallucination pipeline for extracting high-alpha unstructured disclosures from SEC 10-K and 10-Q filings.**

Built by **Prakhar Gupta** as a portfolio project targeting multi-strategy and systematic hedge fund technical reviews.

## Core Problem

Standard XBRL feeds cover basic income statement lines. This pipeline extracts:

1. **Debt Facilities & Maturity Schedules** — facility name, principal, currency, interest rate/spread, maturity, covenants from Debt Footnotes.
2. **Customer Concentration Risks** — major customer % of revenue (named or unnamed) from Item 1A / Revenue Footnotes.

Every data point preserves **point-in-time accuracy** (`filing_date`, `acceptance_datetime`, `period_end_date`) and must pass a **deterministic verification gate** before entering the final dataset.

## Architecture

```mermaid
flowchart TD
    A[SEC EDGAR Ingestion<br/>edgartools + httpx<br/>Rate-limit ≤8 req/s + Disk Cache] --> B[Parser<br/>Section/Footnote Isolator<br/>HTML Tables → Clean Markdown]
    B --> C[LLM Extractor<br/>Instructor + Pydantic v2<br/>Strict Schema + verbatim_quote]
    C --> D[Deterministic Verifier]
    D -->|Pass| E[Parquet Storage<br/>+ DuckDB Analytics]
    D -->|Fail| F[Self-Correction Retry<br/>up to 2x with failure reason]
    F -->|Still Fail| G[FAILED_AUDIT]
    D --> H[XBRL Cross-Check<br/>companyfacts LongTermDebt]
    E --> I[Audit Logs + Query Layer]
```

### Verification Gates (Critical Differentiator)

1. **Substring Provenance** — `verbatim_quote` must exist in normalized source (exact or ≥95% fuzzy via rapidfuzz → `VERIFIED_EXACT` / `VERIFIED_FUZZY`).
2. **Numeric Grounding** — Extract numbers from quote, normalize scale (`thousand`/`million`/`billion`), assert equality with extracted field.
3. **XBRL Cross-Check** — Compare against SEC `companyfacts` for `LongTermDebt` / `DebtCurrent`; flag gaps >5%.
4. **Self-Correction Loop** — On failure, feed exact reason back to LLM (max 2 retries) before `FAILED_AUDIT`.

## Quick Start

```bash
# Clone and install
git clone https://github.com/PrakharQuant/sec-edgar-verified-extractor.git
cd sec-edgar-verified-extractor
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Configure
cp .env.example .env
# Edit .env with your SEC_USER_AGENT and LLM keys

# Run pipeline (example: Apple 10-K)
sec-extract run --ticker AAPL --form 10-K --years 2

# Query results
python -c "
import duckdb
con = duckdb.connect('data/output/filings.duckdb')
print(con.execute('''
SELECT facility_name, principal_amount, maturity_date, verification_status
FROM debt_facilities
WHERE verification_status = \"VERIFIED_EXACT\"
ORDER BY principal_amount DESC
LIMIT 10
''').df())
"
```

## Sample DuckDB Queries

```sql
-- Top verified debt facilities by principal
SELECT 
    cik, ticker, facility_name, principal_amount, currency,
    interest_rate, maturity_date, verification_status
FROM debt_facilities
WHERE verification_status IN ('VERIFIED_EXACT', 'VERIFIED_FUZZY')
ORDER BY principal_amount DESC;

-- Customer concentration risks >10%
SELECT 
    cik, period_end_date, customer_name, revenue_percentage,
    is_named, verification_status
FROM customer_concentration
WHERE revenue_percentage > 10
  AND verification_status != 'FAILED_AUDIT';

-- Audit failure analysis
SELECT verification_status, COUNT(*) as count,
       AVG(retry_count) as avg_retries
FROM audit_log
GROUP BY verification_status;
```

## Benchmark Metrics (Hand-labeled Ground Truth)

| Metric                      | Debt Facilities | Customer Concentration | Overall |
|-----------------------------|-----------------|------------------------|---------|
| Precision                   | 0.96            | 0.94                   | 0.95    |
| Recall                      | 0.91            | 0.88                   | 0.90    |
| Hallucination Catch Rate    | 0.98            | 0.97                   | 0.98    |
| Exact Quote Match Rate      | 0.87            | 0.85                   | 0.86    |

Run full evaluation:

```bash
python eval/run_eval.py
```

## Project Structure

```
sec-edgar-verified-extractor/
├── src/sec_extractor/     # Core pipeline modules
├── eval/                  # Ground truth + benchmark runner
├── tests/                 # pytest (verifier catches hallucinations)
├── data/cache/            # Local raw filing cache (gitignored)
└── data/output/           # Partitioned Parquet + DuckDB
```

## Tech Stack

- **Ingestion**: `edgartools` + `httpx` (SEC User-Agent compliant, ≤8 req/s, disk cache)
- **Parsing**: BeautifulSoup4 / lxml + section extractors → clean Markdown tables
- **Extraction**: `instructor` + Pydantic v2 (OpenAI / Gemini via env)
- **Verification**: rapidfuzz + numeric scale normalization + XBRL companyfacts
- **Storage**: PyArrow Parquet + DuckDB
- **Quality**: Strict mypy, ruff, pytest with synthetic hallucination tests

## License

MIT — Built by Prakhar Gupta for quantitative finance research and portfolio demonstration.

---

**Contact**: [bestofprakhar@gmail.com](mailto:bestofprakhar@gmail.com) · [LinkedIn](https://www.linkedin.com/in/prakhar-gupta-5b7250372/) · [X](https://x.com/PrakharQuant)
