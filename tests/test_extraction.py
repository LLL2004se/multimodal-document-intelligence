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