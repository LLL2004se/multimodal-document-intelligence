
"""Generate diverse synthetic invoice and PO pairs for robustness evaluation."""

import json
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT = PROJECT_ROOT / "data" / "robustness"
OUT.mkdir(parents=True, exist_ok=True)

SCENARIOS = [
    "clean",
    "vendor_mismatch",
    "quantity_mismatch",
    "missing_item",
    "subtotal_mismatch",
]

PAIRS_PER_SCENARIO = 6


def make_document(path, kind, number, vendor, description,
                  quantity, price, subtotal_override=None):

    actual_subtotal = round(quantity * price, 2)
    printed_subtotal = (
        subtotal_override
        if subtotal_override is not None
        else actual_subtotal
    )

    tax = round(actual_subtotal * 0.08, 2)
    total = round(actual_subtotal + tax, 2)

    c = canvas.Canvas(str(path), pagesize=letter)

    c.setFont("Helvetica-Bold", 18)
    c.drawString(
        55, 740,
        "INVOICE" if kind == "invoice" else "PURCHASE ORDER"
    )

    c.setFont("Helvetica", 11)

    lines = [
        f"Vendor: {vendor}",
        f"{'Invoice' if kind == 'invoice' else 'Purchase Order'} Number: {number}",
        "Date: 2026-10-15",
        "Description          Quantity       Unit Price       Amount",
        f"{description}     {quantity}             ${price:.2f}           ${actual_subtotal:.2f}",
        f"Subtotal: ${printed_subtotal:.2f}",
        f"Tax: ${tax:.2f}",
        f"Grand Total: ${total:.2f}",
    ]

    y = 690
    for line in lines:
        c.drawString(55, y, line)
        y -= 30

    c.save()


def main():
    ground_truth = []
    pair_number = 0

    for scenario in SCENARIOS:
        for _ in range(PAIRS_PER_SCENARIO):

            pair_number += 1

            vendor = f"Northstar Supplies {pair_number}"
            invoice_vendor = vendor

            description = "Industrial Widget"
            invoice_description = description

            po_quantity = 10 + pair_number % 5
            invoice_quantity = po_quantity

            price = round(12.5 + pair_number % 4, 2)

            invoice_subtotal_override = None

            if scenario == "vendor_mismatch":
                invoice_vendor = f"Different Vendor {pair_number}"

            elif scenario == "quantity_mismatch":
                invoice_quantity = po_quantity + 2

            elif scenario == "missing_item":
                invoice_description = "Unlisted Industrial Widget"

            elif scenario == "subtotal_mismatch":
                actual = round(invoice_quantity * price, 2)
                invoice_subtotal_override = round(actual + 5, 2)

            invoice_file = f"invoice_{pair_number:03d}.pdf"
            po_file = f"purchase_order_{pair_number:03d}.pdf"

            make_document(
                OUT / invoice_file,
                "invoice",
                f"INV-{pair_number:04d}",
                invoice_vendor,
                invoice_description,
                invoice_quantity,
                price,
                invoice_subtotal_override,
            )

            make_document(
                OUT / po_file,
                "purchase_order",
                f"PO-{pair_number:04d}",
                vendor,
                description,
                po_quantity,
                price,
            )

            ground_truth.append({
                "pair": pair_number,
                "scenario": scenario,
                "expected_mismatch": scenario != "clean",
                "invoice_file": invoice_file,
                "po_file": po_file,
            })

    truth_file = OUT / "ground_truth.json"
    truth_file.write_text(
        json.dumps(ground_truth, indent=2),
        encoding="utf-8",
    )

    print(f"Generated {len(ground_truth)} invoice-PO pairs.")
    print(f"Generated {len(ground_truth) * 2} PDF documents.")
    print(f"Scenarios: {', '.join(SCENARIOS)}")
    print(f"Dataset location: {OUT}")
    print(f"Ground truth: {truth_file}")


if __name__ == "__main__":
    main()
