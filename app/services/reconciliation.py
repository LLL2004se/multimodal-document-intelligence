
from app.schemas import DocumentData, ReconciliationResult, Discrepancy


def reconcile(
    invoice: DocumentData,
    po: DocumentData | None
) -> ReconciliationResult | None:

    if po is None:
        return None

    issues = []

    # 1. Vendor validation
    if (
        invoice.vendor_name
        and po.vendor_name
        and invoice.vendor_name.casefold() != po.vendor_name.casefold()
    ):
        issues.append(
            Discrepancy(
                code="VENDOR_MISMATCH",
                severity="high",
                message=(
                    f"Invoice vendor '{invoice.vendor_name}' differs "
                    f"from PO vendor '{po.vendor_name}'."
                ),
            )
        )

    # 2. Total validation
    if (
        invoice.total is not None
        and po.total is not None
        and abs(invoice.total - po.total) > 0.01
    ):
        issues.append(
            Discrepancy(
                code="TOTAL_MISMATCH",
                severity="high",
                message=(
                    f"Invoice total {invoice.total:.2f} differs "
                    f"from PO total {po.total:.2f}."
                ),
            )
        )


    # 3. Line-item validation with duplicate-description support
    if invoice.line_items and po.line_items:

        po_by_desc = {}

        for item in po.line_items:
            key = item.description.strip().casefold()
            po_by_desc.setdefault(key, []).append(item)

        for item in invoice.line_items:
            key = item.description.strip().casefold()
            candidates = po_by_desc.get(key, [])

            if not candidates:
                issues.append(
                    Discrepancy(
                        code="ITEM_NOT_IN_PO",
                        severity="medium",
                        message=(
                            f"Invoice item '{item.description}' "
                            "was not found in the purchase order."
                        ),
                    )
                )
                continue

            # Prefer the candidate with matching quantity and price.
            exact_match = next(
                (
                    candidate for candidate in candidates
                    if abs(item.quantity - candidate.quantity) <= 0.001
                    and abs(item.unit_price - candidate.unit_price) <= 0.01
                ),
                None,
            )

            # If no exact match exists, compare against the first candidate.
            match = exact_match if exact_match is not None else candidates[0]

            candidates.remove(match)

            if not exact_match:
                if abs(item.quantity - match.quantity) > 0.001:
                    issues.append(
                        Discrepancy(
                            code="QUANTITY_MISMATCH",
                            severity="high",
                            message=(
                                f"Quantity differs for '{item.description}': "
                                f"invoice {item.quantity}, PO {match.quantity}."
                            ),
                        )
                    )

                if abs(item.unit_price - match.unit_price) > 0.01:
                    issues.append(
                        Discrepancy(
                            code="PRICE_MISMATCH",
                            severity="high",
                            message=(
                                f"Unit price differs for '{item.description}': "
                                f"invoice {item.unit_price}, PO {match.unit_price}."
                            ),
                        )
                    )

        # Detect PO items that were not present in the invoice.
        for key, remaining_items in po_by_desc.items():
            for item in remaining_items:
                issues.append(
                    Discrepancy(
                        code="ITEM_MISSING_FROM_INVOICE",
                        severity="medium",
                        message=(
                            f"Purchase order item '{item.description}' "
                            "was not found in the invoice."
                        ),
                    )
                )



    # 4. Subtotal and total arithmetic validation
    for doc, label in ((invoice, "INVOICE"), (po, "PO")):

        if not doc.line_items:
            continue

        calculated_subtotal = sum(
            item.quantity * item.unit_price
            for item in doc.line_items
        )

        # Validate stated subtotal against line-item calculations.
        if (
            doc.subtotal is not None
            and abs(calculated_subtotal - doc.subtotal) > 0.05
        ):
            issues.append(
                Discrepancy(
                    code=f"{label}_SUBTOTAL_MISMATCH",
                    severity="high",
                    message=(
                        f"{label} line-item subtotal "
                        f"({calculated_subtotal:.2f}) does not match "
                        f"stated subtotal ({doc.subtotal:.2f})."
                    ),
                )
            )

        # Validate calculated total.
        if doc.total is not None:
            calculated_total = calculated_subtotal

            if doc.tax is not None:
                calculated_total += doc.tax

            if abs(calculated_total - doc.total) > 0.05:
                issues.append(
                    Discrepancy(
                        code=f"{label}_ARITHMETIC_MISMATCH",
                        severity="high",
                        message=(
                            f"{label} line-item arithmetic "
                            f"({calculated_total:.2f}) does not match "
                            f"total ({doc.total:.2f})."
                        ),
                    )
                )

    # 5. Human review decision
    review = (
        bool(issues)
        or invoice.confidence < 0.75
        or po.confidence < 0.75
    )

    return ReconciliationResult(
        matched=not issues,
        discrepancies=issues,
        invoice_total=invoice.total,
        po_total=po.total,
        requires_review=review,
    )
