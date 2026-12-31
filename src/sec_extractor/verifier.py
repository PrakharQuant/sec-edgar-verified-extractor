"""Deterministic substring, numeric scaling, and XBRL reconciliation engine."""

import re
from typing import Any

from loguru import logger
from rapidfuzz import fuzz

from .config import settings
from .schemas import VerificationStatus


SCALE_MULTIPLIERS = {
    "thousand": 1_000,
    "thousands": 1_000,
    "million": 1_000_000,
    "millions": 1_000_000,
    "billion": 1_000_000_000,
    "billions": 1_000_000_000,
    "k": 1_000,
    "m": 1_000_000,
    "b": 1_000_000_000,
}


class Verifier:
    """Zero-hallucination verification gate."""

    def __init__(self) -> None:
        self.fuzzy_threshold = settings.fuzzy_threshold

    def verify_substring(self, quote: str, source_chunk: str) -> tuple[VerificationStatus, float]:
        """Check that verbatim_quote exists in the source (exact or fuzzy)."""
        normalized_source = self._normalize(source_chunk)
        normalized_quote = self._normalize(quote)

        if normalized_quote in normalized_source:
            return VerificationStatus.VERIFIED_EXACT, 100.0

        score = fuzz.partial_ratio(normalized_quote, normalized_source)
        if score >= self.fuzzy_threshold:
            return VerificationStatus.VERIFIED_FUZZY, score

        return VerificationStatus.FAILED_AUDIT, score

    def verify_numeric_grounding(
        self, quote: str, extracted_amount: float | None, field_name: str = "principal"
    ) -> tuple[bool, str]:
        """Extract numbers from quote, apply scale, and match extracted amount."""
        if extracted_amount is None:
            return True, "No numeric field to ground"

        numbers = self._extract_numbers_with_scale(quote)
        if not numbers:
            return False, f"No numbers found in quote for {field_name}"

        for num, scale in numbers:
            scaled = num * scale
            # Allow 1% tolerance for rounding
            if abs(scaled - extracted_amount) / max(extracted_amount, 1) < 0.01:
                return True, f"Grounded: {num} x {scale} = {scaled}"

        return False, f"No scaled number matched {extracted_amount}. Found: {numbers}"

    def _extract_numbers_with_scale(self, text: str) -> list[tuple[float, float]]:
        """Return list of (number, scale_multiplier) pairs from text."""
        results: list[tuple[float, float]] = []
        # Match patterns like $1.2 billion, 1,200 million, 500 thousand, etc.
        pattern = r"\$?\s*([\d,]+\.?\d*)\s*(thousand|thousands|million|millions|billion|billions|k|m|b)?"
        for match in re.finditer(pattern, text, re.IGNORECASE):
            num_str = match.group(1).replace(",", "")
            try:
                num = float(num_str)
            except ValueError:
                continue
            scale_word = (match.group(2) or "").lower()
            scale = SCALE_MULTIPLIERS.get(scale_word, 1.0)
            results.append((num, scale))
        return results

    def xbrl_cross_check(
        self, companyfacts: dict[str, Any], total_extracted_debt: float
    ) -> tuple[float | None, bool]:
        """Compare extracted debt against XBRL LongTermDebt / DebtCurrent."""
        if not companyfacts or "facts" not in companyfacts:
            return None, True  # No data to contradict

        us_gaap = companyfacts.get("facts", {}).get("us-gaap", {})
        long_term = self._get_latest_value(us_gaap, "LongTermDebt")
        current = self._get_latest_value(us_gaap, "DebtCurrent")

        if long_term is None and current is None:
            return None, True

        xbrl_total = (long_term or 0) + (current or 0)
        if xbrl_total == 0:
            return None, True

        gap_pct = abs(total_extracted_debt - xbrl_total) / xbrl_total * 100
        within_tolerance = gap_pct <= settings.xbrl_tolerance_pct
        return gap_pct, within_tolerance

    def _get_latest_value(self, us_gaap: dict[str, Any], concept: str) -> float | None:
        concept_data = us_gaap.get(concept, {})
        units = concept_data.get("units", {})
        # Prefer USD
        for unit_key in ["USD", "usd"]:
            if unit_key in units and units[unit_key]:
                # Take the most recent by end date
                sorted_vals = sorted(
                    units[unit_key],
                    key=lambda x: x.get("end", ""),
                    reverse=True,
                )
                if sorted_vals:
                    return float(sorted_vals[0].get("val", 0))
        return None

    def _normalize(self, text: str) -> str:
        text = re.sub(r"\s+", " ", text.lower())
        return text.replace(",", "").replace("$", "").strip()
