"""Tests proving hallucinated quotes and numbers are caught by the verifier."""

import pytest

from sec_extractor.verifier import Verifier
from sec_extractor.schemas import VerificationStatus


@pytest.fixture
def verifier() -> Verifier:
    return Verifier()


SOURCE = """
As of December 31, 2024, the Company had a $5.0 billion revolving credit facility maturing March 2029.
Interest is SOFR plus 1.25 percent. Senior notes of $2,500 million mature in 2030.
One major customer represented 18 percent of revenue.
"""


def test_exact_quote_passes(verifier: Verifier) -> None:
    quote = "the Company had a $5.0 billion revolving credit facility"
    status, score = verifier.verify_substring(quote, SOURCE)
    assert status == VerificationStatus.VERIFIED_EXACT
    assert score == 100.0


def test_hallucinated_quote_fails(verifier: Verifier) -> None:
    quote = "the Company had a $10 billion term loan facility that does not exist"
    status, score = verifier.verify_substring(quote, SOURCE)
    assert status == VerificationStatus.FAILED_AUDIT
    assert score < 95.0


def test_fuzzy_quote_passes(verifier: Verifier) -> None:
    # Slight rephrasing but high overlap
    quote = "Company had a $5.0 billion revolving credit facility maturing"
    status, score = verifier.verify_substring(quote, SOURCE)
    assert status in (VerificationStatus.VERIFIED_EXACT, VerificationStatus.VERIFIED_FUZZY)


def test_numeric_grounding_billion(verifier: Verifier) -> None:
    quote = "a $5.0 billion revolving credit facility"
    ok, msg = verifier.verify_numeric_grounding(quote, 5_000_000_000)
    assert ok, msg


def test_numeric_grounding_million(verifier: Verifier) -> None:
    quote = "Senior notes of $2,500 million mature"
    ok, msg = verifier.verify_numeric_grounding(quote, 2_500_000_000)
    assert ok, msg


def test_numeric_mismatch_fails(verifier: Verifier) -> None:
    quote = "a $5.0 billion revolving credit facility"
    ok, msg = verifier.verify_numeric_grounding(quote, 1_000_000_000)  # Wrong amount
    assert not ok


def test_scale_thousand(verifier: Verifier) -> None:
    quote = "facility of 500 thousand"
    ok, _ = verifier.verify_numeric_grounding(quote, 500_000)
    assert ok
