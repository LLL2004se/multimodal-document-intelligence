
"""Evaluate OCR extraction against synthetic invoice and PO ground truth."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import json
import tempfile

from app.services.extraction import extract_document


def norm(value):
    return str(value).strip().casefold() if value is not None else ""


def numeric_match(predicted, expected, tolerance=0.01):
    if predicted is None or expected is None:
        return False
    return abs(float(predicted) - float(expected)) <= tolerance


def main():
    gt_path = PROJECT_ROOT / "data" / "synthetic" / "ground_truth.json"

    if not gt_path.exists():
        raise SystemExit("Run python scripts/generate_dataset.py first.")

    truth = json.loads(gt_path.read_text(encoding="utf-8"))

    field_checks = {
        "document_type": [],
        "document_number": [],
        "vendor_name": [],
        "document_date": [],
        "subtotal": [],
        "tax": [],
        "total": [],
        "quantity": [],
        "unit_price": [],
        "line_item_amount": [],
    }

    failures = 0

    print(f"Evaluating {len(truth)} documents...\n")

    for index, item in enumerate(truth, 1):
        path = PROJECT_ROOT / "data" / "synthetic" / item["file"]

        try:
            with tempfile.TemporaryDirectory() as tmp:
                prediction, _, _ = extract_document(str(path), tmp)

            checks = {
                "document_type": (
                    norm(prediction.document_type)
                    == norm(item["document_type"])
                ),
                "document_number": (
                    norm(prediction.document_number)
                    == norm(item["document_number"])
                ),
                "vendor_name": (
                    norm(prediction.vendor_name)
                    == norm(item["vendor_name"])
                ),
                "document_date": (
                    norm(prediction.document_date)
                    == norm("2026-10-15")
                ),
                "subtotal": numeric_match(
                    prediction.subtotal, item["subtotal"]
                ),
                "tax": numeric_match(
                    prediction.tax, item["tax"]
                ),
                "total": numeric_match(
                    prediction.total, item["total"]
                ),
                "quantity": (
                    bool(prediction.line_items)
                    and abs(
                        prediction.line_items[0].quantity
                        - item["quantity"]
                    ) <= 0.001
                ),
                "unit_price": (
                    bool(prediction.line_items)
                    and numeric_match(
                        prediction.line_items[0].unit_price,
                        item["unit_price"],
                    )
                ),
                "line_item_amount": (
                    bool(prediction.line_items)
                    and numeric_match(
                        prediction.line_items[0].amount,
                        item["subtotal"],
                    )
                ),
            }

            for field, passed in checks.items():
                field_checks[field].append(passed)

            print(
                f"[{index}/{len(truth)}] "
                f"{item['file']} - "
                f"{sum(checks.values())}/{len(checks)} fields correct"
            )

        except Exception as error:
            failures += 1
            print(f"FAILED: {item['file']}: {error}")

            for values in field_checks.values():
                values.append(False)

    metrics = {}

    total_correct = 0
    total_fields = 0

    for field, values in field_checks.items():
        correct = sum(values)
        evaluated = len(values)

        metrics[field + "_accuracy"] = (
            round(correct / evaluated, 4) if evaluated else 0
        )

        metrics[field + "_correct"] = correct
        metrics[field + "_evaluated"] = evaluated

        total_correct += correct
        total_fields += evaluated

    metrics["overall_field_accuracy"] = (
        round(total_correct / total_fields, 4)
        if total_fields else 0
    )

    metrics["documents_evaluated"] = len(truth)
    metrics["extraction_failures"] = failures

    metrics["note"] = (
        "Synthetic-data OCR baseline using clean generated PDFs. "
        "Results do not represent real-world OCR accuracy."
    )

    output_dir = PROJECT_ROOT / "evaluation"
    output_dir.mkdir(exist_ok=True)

    output_file = output_dir / "results.json"
    output_file.write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print("\n========== EVALUATION RESULTS ==========")
    print(json.dumps(metrics, indent=2))
    print(f"\nResults saved to: {output_file}")


if __name__ == "__main__":
    main()
