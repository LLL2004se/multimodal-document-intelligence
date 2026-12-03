
"""Evaluate reconciliation across diverse synthetic document scenarios."""

import sys
import json
import tempfile
from pathlib import Path
from collections import defaultdict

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
    dataset_dir = PROJECT_ROOT / "data" / "robustness"
    truth_path = dataset_dir / "ground_truth.json"

    if not truth_path.exists():
        raise SystemExit("Run scripts/generate_robust_dataset.py first.")

    truth = json.loads(truth_path.read_text(encoding="utf-8"))

    tp = tn = fp = fn = 0
    failures = []
    results = []
    scenario_stats = defaultdict(
        lambda: {"correct": 0, "evaluated": 0}
    )

    print("Evaluating robustness dataset...\n")

    for item in truth:
        pair = item["pair"]
        scenario = item["scenario"]
        expected = item["expected_mismatch"]

        invoice_path = dataset_dir / item["invoice_file"]
        po_path = dataset_dir / item["po_file"]

        try:
            with tempfile.TemporaryDirectory() as tmp:
                temp_dir = Path(tmp)

                invoice, _, _ = extract_document(
                    str(invoice_path), str(temp_dir / "invoice")
                )

                po, _, _ = extract_document(
                    str(po_path), str(temp_dir / "po")
                )

                result = reconcile(invoice, po)

            if result is None:
                raise RuntimeError("Reconciliation returned None.")

            predicted = not result.matched
            correct = predicted == expected

            if expected and predicted:
                tp += 1
                outcome = "TRUE POSITIVE"

            elif not expected and not predicted:
                tn += 1
                outcome = "TRUE NEGATIVE"

            elif predicted:
                fp += 1
                outcome = "FALSE POSITIVE"

            else:
                fn += 1
                outcome = "FALSE NEGATIVE"

            scenario_stats[scenario]["evaluated"] += 1
            scenario_stats[scenario]["correct"] += int(correct)

            codes = [
                issue.code for issue in result.discrepancies
            ]

            results.append({
                "pair": pair,
                "scenario": scenario,
                "expected_mismatch": expected,
                "predicted_mismatch": predicted,
                "correct": correct,
                "outcome": outcome,
                "discrepancy_codes": codes,
            })

            print(
                f"[{pair:02d}/30] {scenario}: "
                f"{outcome} | {codes}"
            )

        except Exception as error:
            failures.append({
                "pair": pair,
                "scenario": scenario,
                "error": str(error),
            })
            print(f"[{pair:02d}/30] FAILED: {error}")

    metrics = calculate_metrics(tp, tn, fp, fn)

    scenario_metrics = {}

    for scenario, stats in scenario_stats.items():
        evaluated = stats["evaluated"]
        scenario_metrics[scenario] = {
            "correct": stats["correct"],
            "evaluated": evaluated,
            "accuracy": round(
                stats["correct"] / evaluated, 4
            ) if evaluated else 0,
        }

    report = {
        "evaluation": "Diverse synthetic reconciliation robustness",
        "overall_metrics": metrics,
        "scenario_metrics": scenario_metrics,
        "evaluation_failures": failures,
        "results": results,
        "note": (
            "Results use clean synthetic PDFs and do not represent "
            "real-world OCR or reconciliation performance."
        ),
    }

    output_dir = PROJECT_ROOT / "evaluation"
    output_dir.mkdir(exist_ok=True)

    output_file = output_dir / "robustness_results.json"
    output_file.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\n========== ROBUSTNESS RESULTS ==========")
    print(json.dumps(report, indent=2))
    print(f"\nReport saved to: {output_file}")


if __name__ == "__main__":
    main()
