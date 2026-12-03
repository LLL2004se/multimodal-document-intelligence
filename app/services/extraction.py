import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from app.schemas import DocumentData, LineItem, FieldEvidence
from app.services.rendering import render_document
from app.services.ocr import ocr_image

MONEY = r"[-+]?\$?\s*\d[\d,]*(?:\.\d{1,2})?"
def _money(value):
    try: return float(re.sub(r"[$,\s]", "", value))
    except (ValueError, TypeError): return None


def extract_line_items_from_boxes(page_boxes: list[dict]) -> list[LineItem]:
    """Extract invoice line items by grouping OCR words into their original lines."""

    grouped_lines = {}

    for page in page_boxes:
        for word in page["words"]:
            # Use Tesseract's original line metadata.
            line_key = (
                page["page"],
                word.get("block_num", 0),
                word.get("par_num", 0),
                word.get("line_num", 0),
            )

            grouped_lines.setdefault(line_key, []).append(word)

    items = []

    for words in grouped_lines.values():
        words = sorted(words, key=lambda word: word["left"])

        line = " ".join(word["text"] for word in words).strip()

        # Expected structure:
        # Description | Quantity | Unit Price | Amount
        pattern = (
    r"^(.+?)\s+"
    r"(\d+(?:\.\d+)?)\s+"
    r"\$?\s*([\d,]+(?:\.\d{1,2})?)\s+"
    r"\$?\s*([\d,]+(?:\.\d{1,2})?)\s*$"
)

        match = re.match(pattern, line)

        if not match:
            continue

        description = match.group(1).strip()

        if any(
            keyword in description.lower()
            for keyword in ("description", "item", "subtotal", "total")
        ):
            continue

        quantity = float(match.group(2))
        unit_price = _money(match.group(3))
        amount = _money(match.group(4))

        if unit_price is None or amount is None:
            continue

        items.append(
            LineItem(
                description=description,
                quantity=quantity,
                unit_price=unit_price,
                amount=amount,
            )
        )

    return items

def extract_total_from_boxes(page_boxes: list[dict]):
    """Recover grand total using OCR word coordinates."""

    for page in page_boxes:
        words = page["words"]

        for grand in words:
            if grand["text"].strip().lower() != "grand":
                continue

            grand_center = grand["top"] + grand["height"] / 2

            for total in words:
                if total["text"].strip().lower().rstrip(":") != "total":
                    continue

                total_center = total["top"] + total["height"] / 2

                if abs(grand_center - total_center) > 20:
                    continue

                label_right = max(
                    grand["left"] + grand["width"],
                    total["left"] + total["width"],
                )

                row_center = (grand_center + total_center) / 2

                amounts = []

                for word in words:
                    word_center = word["top"] + word["height"] / 2

                    if word["left"] <= label_right:
                        continue

                    if abs(word_center - row_center) > 20:
                        continue

                    value = word["text"].strip()

                    if re.fullmatch(
                        r"[$€£₹]?\s*\d[\d,]*(?:\.\d{1,2})?",
                        value,
                    ):
                        amount = _money(value)

                        if amount is not None:
                            amounts.append((word["left"], amount))

                if amounts:
                    return max(amounts, key=lambda item: item[0])[1]

    return None

def extract_with_regex(text: str, confidence: float = 0.0) -> DocumentData:
    low = text.lower()
    dtype = "invoice" if "invoice" in low else ("purchase_order" if "purchase order" in low or re.search(r"\bpo\b", low) else "unknown")
    def find(pattern):
        m = re.search(pattern, text, re.I | re.M)
        return m.group(1).strip() if m else None
    number = find(r"(?:invoice\s*(?:no|number|#)|purchase\s*order\s*(?:no|number|#)|\bPO\s*(?:no|number|#)?)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9\-\/]+)")
    vendor = find(r"(?:vendor|supplier|from)\s*[:\-]\s*(.+)")
    date = find(r"(?:invoice\s*date|date)\s*[:\-]\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})")
    currency = "USD" if "$" in text else ("INR" if "₹" in text or "INR" in text else "USD")
    def total_for(label):
        m = re.search(rf"\b{label}\b\s*[:\-]?\s*({MONEY})", text, re.I)
        return _money(m.group(1)) if m else None
    total = total_for("grand total") or total_for("total")
    subtotal, tax = total_for("subtotal"), total_for("tax")
    # Parse simple tabular rows: description quantity unit-price amount.
    items = []
    for line in text.splitlines():
        m = re.match(r"^\s*(.+?)\s{1,}(\d+(?:\.\d+)?)\s{1,}([$₹]?\s*[\d,]+(?:\.\d{1,2})?)\s{1,}([$₹]?\s*[\d,]+(?:\.\d{1,2})?)\s*$", line)
        if m and not any(k in m.group(1).lower() for k in ("description", "item")):
            qty, price, amount = float(m.group(2)), _money(m.group(3)), _money(m.group(4))
            items.append(LineItem(description=m.group(1).strip(), quantity=qty,
                                  unit_price=price or 0, amount=amount or 0))
    warnings = []
    if not number: warnings.append("Document number was not confidently extracted.")
    if total is None: warnings.append("Total was not found.")
    if not items: warnings.append("No line items were parsed by the OCR baseline.")
    score = min(1.0, confidence * 0.55 + (0.15 if number else 0) +
                (0.15 if total is not None else 0) + (0.15 if items else 0))
    return DocumentData(document_type=dtype, document_number=number, vendor_name=vendor,
        document_date=date, currency=currency, subtotal=subtotal, tax=tax, total=total,
        line_items=items, confidence=score, warnings=warnings)


def extract_document(path: str, work_dir: str) -> tuple[DocumentData, str, list[dict]]:
    pages = render_document(path, work_dir)
    texts, boxes, conf = [], [], []

    for page_no, page in enumerate(pages, 1):
        result = ocr_image(page)

        texts.append(f"\\n--- PAGE {page_no} ---\\n{result['text']}")

        boxes.append({
            "page": page_no,
            "words": result["boxes"]
        })

        conf.append(result["mean_confidence"])

    full_text = "\\n".join(texts)

    data = extract_with_regex(
        full_text,
        sum(conf) / len(conf) if conf else 0
    )

    if data.total is None:
        recovered_total = extract_total_from_boxes(boxes)

        if recovered_total is not None:
            data.total = recovered_total
            data.warnings = [
                warning for warning in data.warnings
                if warning != "Total was not found."
            ]
            data.confidence = min(1.0, data.confidence + 0.05)


    # Prefer coordinate-based OCR line-item extraction.
    coordinate_items = extract_line_items_from_boxes(boxes)

    if coordinate_items:
        data.line_items = coordinate_items

        # Remove the warning if line items were successfully recovered.
        data.warnings = [
            warning for warning in data.warnings
            if "No line items were parsed" not in warning
        ]

        data.confidence = min(1.0, data.confidence + 0.10)

    return data, full_text, boxes


def map_field_evidence(
    data: DocumentData,
    page_boxes: list[dict]
) -> list[FieldEvidence]:
    """Link extracted fields to the closest matching OCR values and labels."""

    evidence = []

    fields = {
        "document_number": data.document_number,
        "vendor_name": data.vendor_name,
        "document_date": data.document_date,
        "subtotal": data.subtotal,
        "tax": data.tax,
        "total": data.total,
    }

    labels = {
        "document_number": ["invoice", "number", "no", "po"],
        "vendor_name": ["vendor", "supplier", "from"],
        "document_date": ["date"],
        "subtotal": ["subtotal"],
        "tax": ["tax"],
        "total": ["grand", "total"],
    }

    def normalize(value):
        text = str(value).strip().lower()
        cleaned = re.sub(r"[$,\\s]", "", text)

        try:
            number = Decimal(cleaned)
            return format(number.normalize(), "f").replace(".", "")
        except InvalidOperation:
            return re.sub(r"[^a-z0-9]", "", text)

    for field_name, field_value in fields.items():
        if field_value is None:
            continue

        target = normalize(field_value)
        if not target:
            continue

        candidates = []

        for page in page_boxes:
            words = page["words"]

            label_positions = [
                i for i, word in enumerate(words)
                if any(
                    normalize(word["text"]) == normalize(label)
                    for label in labels[field_name]
                )
            ]

            for start in range(len(words)):
                matched_words = []
                combined = ""

                for word in words[start:]:
                    matched_words.append(word)
                    combined += normalize(word["text"])

                    if combined == target:
                        center = (
                            word["top"] + word["height"] / 2
                        )

                        if label_positions:
                            distance = min(
                                abs(
                                    center - (
                                        words[i]["top"]
                                        + words[i]["height"] / 2
                                    )
                                )
                                for i in label_positions
                            )
                        else:
                            distance = float("inf")

                        valid_confidences = [
                            w["confidence"]
                            for w in matched_words
                            if w["confidence"] >= 0
                        ]

                        mean_confidence = (
                            sum(valid_confidences)
                            / len(valid_confidences)
                            / 100
                            if valid_confidences else 0.0
                        )

                        candidates.append({
                            "page_number": page["page"],
                            "words": matched_words.copy(),
                            "distance": distance,
                            "mean_confidence": mean_confidence,
                        })
                        break

                    if len(combined) >= len(target):
                        break

        if candidates:
            best = min(
                candidates,
                key=lambda item: (
                    item["distance"],
                    -item["mean_confidence"],
                ),
            )

            evidence.append(
                FieldEvidence(
                    field_name=field_name,
                    field_value=str(field_value),
                    page_number=best["page_number"],
                    words=best["words"],
                    mean_confidence=best["mean_confidence"],
                )
            )

    return evidence