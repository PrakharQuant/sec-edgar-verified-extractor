"""Instructor LLM extraction with automated self-correction retry loop."""

from typing import Any, TypeVar

import instructor
from loguru import logger
from openai import OpenAI
from pydantic import BaseModel

from .config import settings
from .schemas import CustomerConcentration, DebtFacility, VerificationStatus
from .verifier import Verifier

T = TypeVar("T", bound=BaseModel)


class Extractor:
    """LLM extraction with strict schema and self-correction."""

    def __init__(self) -> None:
        self.verifier = Verifier()
        if settings.llm_provider == "openai":
            client = OpenAI(api_key=settings.openai_api_key)
        else:
            # Gemini via OpenAI-compatible or instructor native
            client = OpenAI(
                api_key=settings.gemini_api_key,
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            )
        self.client = instructor.from_openai(client)
        self.model = settings.get_llm_model()

    def extract_debt_facilities(
        self, section_text: str, max_retries: int | None = None
    ) -> list[DebtFacility]:
        """Extract debt facilities with verification and retry."""
        return self._extract_with_retry(
            section_text,
            DebtFacility,
            system_prompt=(
                "You are a precise financial data extractor. Extract ALL debt facilities "
                "from the provided filing section. For every facility, include a verbatim_quote "
                "that is an EXACT substring from the source text. Never invent numbers or dates."
            ),
            max_retries=max_retries or settings.max_retries,
        )

    def extract_customer_concentration(
        self, section_text: str, max_retries: int | None = None
    ) -> list[CustomerConcentration]:
        return self._extract_with_retry(
            section_text,
            CustomerConcentration,
            system_prompt=(
                "Extract customer concentration disclosures. Include verbatim_quote as exact "
                "substring. Report percentage of revenue for major customers."
            ),
            max_retries=max_retries or settings.max_retries,
        )

    def _extract_with_retry(
        self,
        source_text: str,
        response_model: type[T],
        system_prompt: str,
        max_retries: int,
    ) -> list[T]:
        """Core extraction with self-correction on verification failure."""
        failure_context = ""
        for attempt in range(max_retries + 1):
            try:
                prompt = (
                    f"{failure_context}\n\nSOURCE TEXT:\n{source_text}\n\n"
                    "Extract structured data. Every item MUST have a verbatim_quote "
                    "that is an exact contiguous substring from the SOURCE TEXT above."
                )
                results: list[T] = self.client.chat.completions.create(
                    model=self.model,
                    response_model=list[response_model],
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    max_retries=1,
                )
                # Verify each
                verified: list[T] = []
                all_passed = True
                reasons: list[str] = []
                for item in results:
                    status, score = self.verifier.verify_substring(
                        getattr(item, "verbatim_quote", ""), source_text
                    )
                    if status == VerificationStatus.FAILED_AUDIT:
                        all_passed = False
                        reasons.append(
                            f"Quote not found (score={score:.1f}): "
                            f"{getattr(item, 'verbatim_quote', '')[:80]}..."
                        )
                    # Numeric grounding for debt
                    if hasattr(item, "principal_amount"):
                        ok, msg = self.verifier.verify_numeric_grounding(
                            getattr(item, "verbatim_quote", ""),
                            getattr(item, "principal_amount", None),
                        )
                        if not ok:
                            all_passed = False
                            reasons.append(msg)
                    if status != VerificationStatus.FAILED_AUDIT:
                        verified.append(item)

                if all_passed or attempt == max_retries:
                    logger.info(f"Extraction attempt {attempt+1}: {len(verified)} verified items")
                    return verified

                failure_context = (
                    "PREVIOUS ATTEMPT FAILED VERIFICATION. Reasons:\n"
                    + "\n".join(reasons)
                    + "\nPlease correct the verbatim_quote to be an exact substring "
                    "and ensure numbers match after scale normalization."
                )
                logger.warning(f"Retry {attempt+1} triggered: {reasons}")

            except Exception as e:
                logger.error(f"Extraction error on attempt {attempt+1}: {e}")
                if attempt == max_retries:
                    return []

        return []
