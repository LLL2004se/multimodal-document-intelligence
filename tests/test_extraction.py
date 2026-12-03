from app.services.extraction import extract_with_regex

def test_extracts_invoice_fields():
    text="""INVOICE
Vendor: Acme Ltd
Invoice Number: INV-1001
Date: 2026-10-15
Subtotal: $100.00
Tax: $8.00
Grand Total: $108.00"""
    result=extract_with_regex(text,0.9)
    assert result.document_type=="invoice"
    assert result.document_number=="INV-1001"
    assert result.total==108.0

def test_missing_total_is_warning():
    result=extract_with_regex("INVOICE\\nVendor: Acme",0.5)
    assert result.total is None
    assert any("Total" in w for w in result.warnings)

def test_extract_document_returns_page_level_ocr_evidence(tmp_path):
    from app.services.extraction import extract_document

    from reportlab.pdfgen import canvas

    pdf_path = tmp_path / "invoice.pdf"
    pdf = canvas.Canvas(str(pdf_path))
    pdf.drawString(100, 750, "INVOICE")
    pdf.drawString(100, 720, "Vendor: Acme Ltd")
    pdf.drawString(100, 690, "Invoice Number: INV-1001")
    pdf.drawString(100, 660, "Grand Total: $108.00")
    pdf.save()

    result, full_text, evidence = extract_document(
        str(pdf_path), str(tmp_path / "pages")
    )

    assert result.document_number == "INV-1001"
    assert result.vendor_name is not None
    assert result.total == 108.0

    assert len(evidence) == 1
    assert evidence[0]["page"] == 1
    assert len(evidence[0]["words"]) > 0

    words = evidence[0]["words"]
    assert all(
        {"text", "left", "top", "width", "height", "confidence"} <= word.keys()
        for word in words
    )

def test_map_field_evidence_finds_invoice_fields(tmp_path):
    from app.services.extraction import (
        extract_document,
        map_field_evidence,
    )
    from reportlab.pdfgen import canvas

    pdf_path = tmp_path / "invoice_evidence.pdf"
    pdf = canvas.Canvas(str(pdf_path))

    pdf.drawString(100, 750, "INVOICE")
    pdf.drawString(100, 720, "Vendor: Acme Ltd")
    pdf.drawString(100, 690, "Invoice Number: INV-1001")
    pdf.drawString(100, 660, "Grand Total: $108.00")

    pdf.save()

    data, _, page_boxes = extract_document(
        str(pdf_path), str(tmp_path / "evidence_pages")
    )

    evidence = map_field_evidence(data, page_boxes)

    field_names = {item.field_name for item in evidence}

    assert "document_number" in field_names
    assert "vendor_name" in field_names
    assert "total" in field_names

    total_evidence = next(
        item for item in evidence if item.field_name == "total"
    )

    assert total_evidence.page_number == 1
    assert len(total_evidence.words) > 0

def test_subtotal_evidence_prefers_subtotal_label(tmp_path):
    from app.services.extraction import extract_document, map_field_evidence
    from reportlab.pdfgen import canvas

    pdf_path = tmp_path / "subtotal_evidence.pdf"
    pdf = canvas.Canvas(str(pdf_path))

    pdf.drawString(100, 750, "INVOICE")
    pdf.drawString(100, 720, "Vendor: Acme Ltd")
    pdf.drawString(100, 690, "Invoice Number: INV-1001")
    pdf.drawString(100, 630, "Industrial Widget  11  $13.50  $148.50")
    pdf.drawString(100, 600, "Subtotal: $148.50")
    pdf.drawString(100, 570, "Tax: $11.88")
    pdf.drawString(100, 540, "Grand Total: $160.38")

    pdf.save()

    data, _, page_boxes = extract_document(
        str(pdf_path), str(tmp_path / "subtotal_pages")
    )

    evidence = map_field_evidence(data, page_boxes)

    subtotal = next(
        item for item in evidence if item.field_name == "subtotal"
    )

    subtotal_word_top = min(word.top for word in subtotal.words)

    assert subtotal_word_top > 580


def test_extract_line_items_from_ocr_boxes():
    from app.services.extraction import extract_line_items_from_boxes

    page_boxes = [
        {
            "page": 1,
            "words": [
                {"text": "Industrial", "left": 100, "top": 200, "width": 70, "height": 15,
                 "confidence": 95, "block_num": 1, "par_num": 1, "line_num": 1},
                {"text": "Widget", "left": 175, "top": 200, "width": 45, "height": 15,
                 "confidence": 95, "block_num": 1, "par_num": 1, "line_num": 1},
                {"text": "11", "left": 300, "top": 200, "width": 15, "height": 15,
                 "confidence": 95, "block_num": 1, "par_num": 1, "line_num": 1},
                {"text": "$13.50", "left": 400, "top": 200, "width": 45, "height": 15,
                 "confidence": 95, "block_num": 1, "par_num": 1, "line_num": 1},
                {"text": "$148.50", "left": 500, "top": 200, "width": 50, "height": 15,
                 "confidence": 95, "block_num": 1, "par_num": 1, "line_num": 1},
            ],
        }
    ]

    items = extract_line_items_from_boxes(page_boxes)

    assert len(items) == 1
    assert items[0].description == "Industrial Widget"
    assert items[0].quantity == 11
    assert items[0].unit_price == 13.50
    assert items[0].amount == 148.50


def test_extract_document_parses_line_items_from_pdf(tmp_path):
    from app.services.extraction import extract_document
    from reportlab.pdfgen import canvas

    pdf_path = tmp_path / "line_item_invoice.pdf"
    pdf = canvas.Canvas(str(pdf_path))

    pdf.drawString(100, 750, "INVOICE")
    pdf.drawString(100, 720, "Vendor: Acme Ltd")
    pdf.drawString(100, 690, "Invoice Number: INV-1001")
    pdf.drawString(100, 630, "Description       Quantity       Unit Price       Amount")
    pdf.drawString(100, 600, "Industrial Widget       11       $13.50       $148.50")
    pdf.drawString(100, 570, "Subtotal: $148.50")
    pdf.drawString(100, 540, "Tax: $11.88")
    pdf.drawString(100, 510, "Grand Total: $160.38")

    pdf.save()

    result, full_text, evidence = extract_document(
        str(pdf_path),
        str(tmp_path / "line_item_pages")
    )

    assert len(result.line_items) >= 1

    item = result.line_items[0]

    assert "Industrial" in item.description
    assert item.quantity == 11
    assert item.unit_price == 13.50
    assert item.amount == 148.50


def test_real_pdf_reconciliation_detects_quantity_mismatch(tmp_path):
    from app.services.extraction import extract_document
    from app.services.reconciliation import reconcile
    from reportlab.pdfgen import canvas

    def create_document(path, document_type, quantity, total):
        pdf = canvas.Canvas(str(path))

        pdf.drawString(100, 750, document_type)
        pdf.drawString(100, 720, "Vendor: Acme Ltd")

        if document_type == "INVOICE":
            pdf.drawString(100, 690, "Invoice Number: INV-1001")
        else:
            pdf.drawString(100, 690, "Purchase Order Number: PO-1001")

        pdf.drawString(100, 630, "Description       Quantity       Unit Price       Amount")
        pdf.drawString(
            100, 600,
            f"Industrial Widget       {quantity}       $13.50       ${total:.2f}"
        )
        pdf.drawString(100, 570, f"Subtotal: ${total:.2f}")
        pdf.drawString(100, 540, "Tax: $0.00")
        pdf.drawString(100, 510, f"Grand Total: ${total:.2f}")

        pdf.save()

    invoice_path = tmp_path / "invoice.pdf"
    po_path = tmp_path / "purchase_order.pdf"

    create_document(invoice_path, "INVOICE", 12, 162.00)
    create_document(po_path, "PURCHASE ORDER", 11, 148.50)

    invoice, _, _ = extract_document(
        str(invoice_path), str(tmp_path / "invoice_pages")
    )

    po, _, _ = extract_document(
        str(po_path), str(tmp_path / "po_pages")
    )

    assert len(invoice.line_items) == 1
    assert len(po.line_items) == 1

    result = reconcile(invoice, po)

    assert not result.matched
    assert any(
        item.code == "QUANTITY_MISMATCH"
        for item in result.discrepancies
    )
