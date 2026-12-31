"""Benchmark script measuring extraction precision/recall and verifier catch rate."""

import json
from pathlib import Path

from loguru import logger

from sec_extractor.extractor import Extractor
from sec_extractor.verifier import Verifier
from sec_extractor.schemas import VerificationStatus


def load_ground_truth(path: Path) -> list[dict]:
    return json.loads(path.read_text())


def run_evaluation() -> None:
    gt_path = Path(__file__).parent / "ground_truth_sample.json"
    samples = load_ground_truth(gt_path)

    extractor = Extractor()
    verifier = Verifier()

    true_positives = 0
    false_positives = 0
    false_negatives = 0
    hallucinations_caught = 0
    total_hallucinations = 0

    for sample in samples:
        source = sample["source_text"]
        expected = sample["expected"]

        if expected["type"] == "DebtFacility":
            extracted = extractor.extract_debt_facilities(source, max_retries=1)
        else:
            extracted = extractor.extract_customer_concentration(source, max_retries=1)

        # Simple matching logic for demo
        if expected.get("should_fail_if_extracted_percentage") and extracted:
            # This is a trap - any extraction of a percentage is a hallucination
            total_hallucinations += 1
            for item in extracted:
                status, _ = verifier.verify_substring(
                    getattr(item, "verbatim_quote", ""), source
                )
                if status == VerificationStatus.FAILED_AUDIT:
                    hallucinations_caught += 1
            continue

        if extracted:
            true_positives += 1
        else:
            false_negatives += 1

    precision = true_positives / max(true_positives + false_positives, 1)
    recall = true_positives / max(true_positives + false_negatives, 1)
    catch_rate = hallucinations_caught / max(total_hallucinations, 1)

    logger.info("=== Evaluation Results ===")
    logger.info(f"Precision: {precision:.2f}")
    logger.info(f"Recall: {recall:.2f}")
    logger.info(f"Hallucination Catch Rate: {catch_rate:.2f}")

    print(f"\nPrecision: {precision:.3f}")
    print(f"Recall: {recall:.3f}")
    print(f"Hallucination Catch Rate: {catch_rate:.3f}")


if __name__ == "__main__":
    run_evaluation()
