
"""Evaluate invoice-PO reconciliation against synthetic ground truth."""

import sys
import json
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.services.extraction import extract_document
from app.services.reconciliation import reconcile


def calculate_metrics(tp, tn, fp, fn):
    total = tp + tn + fp + fn

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    return {
        "accuracy": round((tp + tn) / total, 4) if total else 0,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "true_positives": tp,
        "true_negatives": tn,
        "false_positives": fp,
        "false_negatives": fn,
        "pairs_evaluated": total,
    }


def main():
    dataset_dir = PROJECT_ROOT / "data" / "synthetic"
    gt_path = dataset_dir / "ground_truth.json"

    if not gt_path.exists():
        raise SystemExit(
            "Ground truth not found. Run python scripts/generate_dataset.py first."
        )

    truth = json.loads(gt_path.read_text(encoding="utf-8"))
    truth_by_file = {item["file"]: item for item in truth}

    tp = tn = fp = fn = 0
    failures = []
    results = []

    print("Evaluating synthetic invoice-PO reconciliation...\n")

    for index in range(1, 31):
        invoice_name = f"invoice_{index:03d}.pdf"
        po_name = f"purchase_order_{index:03d}.pdf"

        invoice_path = dataset_dir / invoice_name
        po_path = dataset_dir / po_name

        invoice_truth = truth_by_file[invoice_name]
        expected_mismatch = bool(invoice_truth["mismatch"])

        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_dir = Path(tmp)

                invoice, _, _ = extract_document(
                    str(invoice_path), str(temp_dir / "invoice")
                )

                po, _, _ = extract_document(
                    str(po_path), str(temp_dir / "po")
                )

                reconciliation = reconcile(invoice, po)

            if reconciliation is None:
                raise RuntimeError("Reconciliation returned None.")

            predicted_mismatch = not reconciliation.matched

            if expected_mismatch and predicted_mismatch:
                tp += 1
                outcome = "TRUE POSITIVE"

            elif not expected_mismatch and not predicted_mismatch:
                tn += 1
                outcome = "TRUE NEGATIVE"

            elif predicted_mismatch:
                fp += 1
                outcome = "FALSE POSITIVE"

            else:
                fn += 1
                outcome = "FALSE NEGATIVE"

            codes = [
                issue.code for issue in reconciliation.discrepancies
            ]

            results.append({
                "pair": index,
                "invoice": invoice_name,
                "purchase_order": po_name,
                "expected_mismatch": expected_mismatch,
                "predicted_mismatch": predicted_mismatch,
                "outcome": outcome,
                "discrepancy_codes": codes,
            })

            print(
                f"[{index}/30] Pair {index:03d}: "
                f"{outcome} | Discrepancies: {codes}"
            )

        except Exception as error:
            failures.append({
                "pair": index,
                "error": str(error),
            })
            print(f"[{index}/30] Pair {index:03d}: FAILED - {error}")

    metrics = calculate_metrics(tp, tn, fp, fn)

    report = {
        "evaluation": "Synthetic invoice-PO reconciliation",
        "metrics": metrics,
        "evaluation_failures": failures,
        "results": results,
        "note": (
            "Evaluation uses clean, synthetically generated PDFs. "
            "Results do not represent real-world reconciliation performance."
        ),
    }

    output_dir = PROJECT_ROOT / "evaluation"
    output_dir.mkdir(exist_ok=True)

    output_file = output_dir / "reconciliation_results.json"
    output_file.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\n========== RECONCILIATION RESULTS ==========")
    print(json.dumps(metrics, indent=2))
    print(f"Evaluation failures: {len(failures)}")
    print(f"Report saved to: {output_file}")


if __name__ == "__main__":
    main()
