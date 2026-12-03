
from app.schemas import DocumentData, LineItem
from app.services.reconciliation import reconcile


def doc(kind, total, qty=2, price=5, vendor="Acme",
        description="Widget", subtotal=None):
    return DocumentData(
        document_type=kind,
        vendor_name=vendor,
        total=total,
        subtotal=subtotal,
        tax=0,
        confidence=0.95,
        line_items=[
            LineItem(
                description=description,
                quantity=qty,
                unit_price=price,
                amount=qty * price,
            )
        ],
    )


def test_matching_documents():
    result = reconcile(doc("invoice", 10), doc("purchase_order", 10))
    assert result.matched
    assert not result.requires_review


def test_total_mismatch_requires_review():
    result = reconcile(doc("invoice", 12), doc("purchase_order", 10))
    assert not result.matched
    assert result.requires_review
    assert any(x.code == "TOTAL_MISMATCH" for x in result.discrepancies)


def test_quantity_mismatch():
    result = reconcile(
        doc("invoice", 10, qty=2),
        doc("purchase_order", 15, qty=3),
    )
    assert any(x.code == "QUANTITY_MISMATCH" for x in result.discrepancies)


def test_arithmetic_mismatch():
    result = reconcile(doc("invoice", 12), doc("purchase_order", 10))
    assert any(
        x.code == "INVOICE_ARITHMETIC_MISMATCH"
        for x in result.discrepancies
    )


def test_vendor_mismatch():
    result = reconcile(
        doc("invoice", 10, vendor="Acme"),
        doc("purchase_order", 10, vendor="Northstar"),
    )
    assert any(x.code == "VENDOR_MISMATCH" for x in result.discrepancies)


def test_missing_item_in_po():
    result = reconcile(
        doc("invoice", 10, description="Widget"),
        doc("purchase_order", 10, description="Laptop"),
    )
    assert any(x.code == "ITEM_NOT_IN_PO" for x in result.discrepancies)


def test_unit_price_mismatch():
    result = reconcile(
        doc("invoice", 10, price=5),
        doc("purchase_order", 12, price=6),
    )
    assert any(x.code == "PRICE_MISMATCH" for x in result.discrepancies)


def test_no_purchase_order_returns_none():
    result = reconcile(doc("invoice", 10), None)
    assert result is None


def test_invoice_subtotal_mismatch():
    result = reconcile(
        doc("invoice", 10, subtotal=8),
        doc("purchase_order", 10, subtotal=10),
    )
    assert any(
        x.code == "INVOICE_SUBTOTAL_MISMATCH"
        for x in result.discrepancies
    )


def test_po_subtotal_mismatch():
    result = reconcile(
        doc("invoice", 10, subtotal=10),
        doc("purchase_order", 10, subtotal=8),
    )
    assert any(
        x.code == "PO_SUBTOTAL_MISMATCH"
        for x in result.discrepancies
    )


def test_duplicate_line_items_are_matched_individually():
    invoice = DocumentData(
        document_type="invoice",
        vendor_name="Acme",
        subtotal=15,
        tax=0,
        total=15,
        confidence=0.95,
        line_items=[
            LineItem(description="Widget", quantity=1, unit_price=5, amount=5),
            LineItem(description="Widget", quantity=2, unit_price=5, amount=10),
        ],
    )

    po = DocumentData(
        document_type="purchase_order",
        vendor_name="Acme",
        subtotal=15,
        tax=0,
        total=15,
        confidence=0.95,
        line_items=[
            LineItem(description="Widget", quantity=1, unit_price=5, amount=5),
            LineItem(description="Widget", quantity=2, unit_price=5, amount=10),
        ],
    )

    result = reconcile(invoice, po)

    assert result.matched
    assert not any(
        item.code in {"QUANTITY_MISMATCH", "PRICE_MISMATCH", "ITEM_NOT_IN_PO"}
        for item in result.discrepancies
    )


def test_missing_po_item_in_invoice():
    invoice = DocumentData(
        document_type="invoice",
        vendor_name="Acme",
        subtotal=20,
        tax=0,
        total=20,
        confidence=0.95,
        line_items=[
            LineItem(
                description="Laptop",
                quantity=2,
                unit_price=10,
                amount=20,
            ),
        ],
    )

    po = DocumentData(
        document_type="purchase_order",
        vendor_name="Acme",
        subtotal=30,
        tax=0,
        total=30,
        confidence=0.95,
        line_items=[
            LineItem(
                description="Laptop",
                quantity=2,
                unit_price=10,
                amount=20,
            ),
            LineItem(
                description="Mouse",
                quantity=1,
                unit_price=10,
                amount=10,
            ),
        ],
    )

    result = reconcile(invoice, po)

    assert not result.matched
    assert any(
        item.code == "ITEM_MISSING_FROM_INVOICE"
        for item in result.discrepancies
    )


def test_multiple_different_line_items_match_correctly():
    invoice = DocumentData(
        document_type="invoice",
        vendor_name="Acme",
        subtotal=170,
        tax=0,
        total=170,
        confidence=0.95,
        line_items=[
            LineItem(
                description="Laptop",
                quantity=2,
                unit_price=50,
                amount=100,
            ),
            LineItem(
                description="Mouse",
                quantity=5,
                unit_price=10,
                amount=50,
            ),
            LineItem(
                description="Keyboard",
                quantity=2,
                unit_price=10,
                amount=20,
            ),
        ],
    )

    po = DocumentData(
        document_type="purchase_order",
        vendor_name="Acme",
        subtotal=170,
        tax=0,
        total=170,
        confidence=0.95,
        line_items=[
            LineItem(
                description="Laptop",
                quantity=2,
                unit_price=50,
                amount=100,
            ),
            LineItem(
                description="Mouse",
                quantity=5,
                unit_price=10,
                amount=50,
            ),
            LineItem(
                description="Keyboard",
                quantity=2,
                unit_price=10,
                amount=20,
            ),
        ],
    )

    result = reconcile(invoice, po)

    assert result.matched
    assert not result.requires_review
    assert result.discrepancies == []


def test_price_mismatch_in_one_of_multiple_items():
    invoice = DocumentData(
        document_type="invoice",
        vendor_name="Acme",
        subtotal=180,
        tax=0,
        total=180,
        confidence=0.95,
        line_items=[
            LineItem(
                description="Laptop",
                quantity=2,
                unit_price=50,
                amount=100,
            ),
            LineItem(
                description="Mouse",
                quantity=5,
                unit_price=12,
                amount=60,
            ),
            LineItem(
                description="Keyboard",
                quantity=2,
                unit_price=10,
                amount=20,
            ),
        ],
    )

    po = DocumentData(
        document_type="purchase_order",
        vendor_name="Acme",
        subtotal=170,
        tax=0,
        total=170,
        confidence=0.95,
        line_items=[
            LineItem(
                description="Laptop",
                quantity=2,
                unit_price=50,
                amount=100,
            ),
            LineItem(
                description="Mouse",
                quantity=5,
                unit_price=10,
                amount=50,
            ),
            LineItem(
                description="Keyboard",
                quantity=2,
                unit_price=10,
                amount=20,
            ),
        ],
    )

    result = reconcile(invoice, po)

    assert not result.matched
    assert any(
        item.code == "PRICE_MISMATCH"
        for item in result.discrepancies
    )


def test_quantity_mismatch_in_one_of_multiple_items():
    invoice = DocumentData(
        document_type="invoice",
        vendor_name="Acme",
        subtotal=180,
        tax=0,
        total=180,
        confidence=0.95,
        line_items=[
            LineItem(
                description="Laptop",
                quantity=2,
                unit_price=50,
                amount=100,
            ),
            LineItem(
                description="Mouse",
                quantity=6,
                unit_price=10,
                amount=60,
            ),
            LineItem(
                description="Keyboard",
                quantity=2,
                unit_price=10,
                amount=20,
            ),
        ],
    )

    po = DocumentData(
        document_type="purchase_order",
        vendor_name="Acme",
        subtotal=170,
        tax=0,
        total=170,
        confidence=0.95,
        line_items=[
            LineItem(
                description="Laptop",
                quantity=2,
                unit_price=50,
                amount=100,
            ),
            LineItem(
                description="Mouse",
                quantity=5,
                unit_price=10,
                amount=50,
            ),
            LineItem(
                description="Keyboard",
                quantity=2,
                unit_price=10,
                amount=20,
            ),
        ],
    )

    result = reconcile(invoice, po)

    assert not result.matched
    assert any(
        item.code == "QUANTITY_MISMATCH"
        for item in result.discrepancies
    )
