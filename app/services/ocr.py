
from PIL import Image, ImageOps, ImageEnhance, ImageFilter
import pytesseract
from app.config import settings


def ocr_image(path: str) -> dict:
    if settings.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd

    image = Image.open(path).convert("RGB")

    # Mild preprocessing helps low-contrast scans without destroying layout.
    gray = ImageOps.grayscale(image)
    gray = ImageOps.autocontrast(gray)
    gray = ImageEnhance.Sharpness(gray).enhance(1.4)

    data = pytesseract.image_to_data(
        gray,
        output_type=pytesseract.Output.DICT
    )

    text = pytesseract.image_to_string(gray)

    boxes = []

    for i, word in enumerate(data["text"]):
        word = word.strip()

        if word:
            try:
                confidence = float(data["conf"][i])
            except (ValueError, TypeError):
                confidence = -1.0

            boxes.append({
                "text": word,
                "left": data["left"][i],
                "top": data["top"][i],
                "width": data["width"][i],
                "height": data["height"][i],
                "confidence": confidence,
                "block_num": data["block_num"][i],
                "par_num": data["par_num"][i],
                "line_num": data["line_num"][i],
            })

    confidences = [
        box["confidence"]
        for box in boxes
        if box["confidence"] >= 0
    ]

    mean_confidence = (
        sum(confidences) / len(confidences) / 100
        if confidences else 0.0
    )

    return {
        "text": text,
        "boxes": boxes,
        "mean_confidence": mean_confidence
    }
