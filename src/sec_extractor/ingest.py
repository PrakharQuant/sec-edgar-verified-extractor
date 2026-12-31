"""Rate-limited SEC EDGAR client with local disk caching and XBRL companyfacts fetcher."""

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import settings
from .schemas import FilingMetadata

# SEC rate limit compliance
_last_request_time: float = 0.0
_min_interval = 1.0 / settings.max_requests_per_second


def _rate_limit() -> None:
    """Enforce SEC rate limit of <= 8 requests per second."""
    global _last_request_time
    elapsed = time.time() - _last_request_time
    if elapsed < _min_interval:
        time.sleep(_min_interval - elapsed)
    _last_request_time = time.time()


class EdgarClient:
    """Compliant SEC EDGAR client with caching."""

    BASE_URL = "https://www.sec.gov"
    COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts"

    def __init__(self) -> None:
        self.cache_dir = settings.cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.client = httpx.Client(
            headers={"User-Agent": settings.sec_user_agent},
            timeout=30.0,
            follow_redirects=True,
        )

    def _cache_path(self, key: str) -> Path:
        safe_key = key.replace("/", "_").replace(":", "_")
        return self.cache_dir / f"{safe_key}.json"

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def _get(self, url: str, use_cache: bool = True) -> dict[str, Any] | str:
        cache_file = self._cache_path(url)
        if use_cache and cache_file.exists():
            logger.debug(f"Cache hit: {url}")
            content = cache_file.read_text(encoding="utf-8")
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                return content

        _rate_limit()
        logger.info(f"Fetching: {url}")
        response = self.client.get(url)
        if response.status_code == 429:
            logger.warning("Rate limited by SEC, backing off")
            time.sleep(10)
            response = self.client.get(url)
        response.raise_for_status()

        content_type = response.headers.get("content-type", "")
        if "json" in content_type:
            data = response.json()
            cache_file.write_text(json.dumps(data), encoding="utf-8")
            return data
        else:
            text = response.text
            cache_file.write_text(text, encoding="utf-8")
            return text

    def get_company_filings(self, cik: str, form_type: str = "10-K", limit: int = 5) -> list[FilingMetadata]:
        """Fetch recent filings metadata for a CIK."""
        # Pad CIK to 10 digits
        cik_padded = cik.zfill(10)
        url = f"{self.BASE_URL}/cgi-bin/browse-edgar?action=getcompany&CIK={cik_padded}&type={form_type}&dateb=&owner=include&count={limit}&output=atom"
        # Simplified: in production use edgartools for robust parsing
        # Here we return a stub that would be populated by edgartools
        logger.info(f"Listing {form_type} filings for CIK {cik}")
        # Placeholder - real implementation uses edgartools.Company
        return []

    def get_filing_html(self, accession: str, cik: str) -> str:
        """Fetch raw filing HTML with caching."""
        cik_padded = cik.zfill(10)
        accession_clean = accession.replace("-", "")
        url = f"{self.BASE_URL}/Archives/edgar/data/{cik_padded}/{accession_clean}/{accession}-index.html"
        result = self._get(url, use_cache=True)
        return result if isinstance(result, str) else json.dumps(result)

    def get_companyfacts(self, cik: str) -> dict[str, Any]:
        """Fetch XBRL companyfacts JSON for debt reconciliation."""
        cik_padded = cik.zfill(10)
        url = f"{self.COMPANYFACTS_URL}/CIK{cik_padded}.json"
        result = self._get(url)
        if isinstance(result, dict):
            return result
        return {}

    def close(self) -> None:
        self.client.close()
