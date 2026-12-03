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
    data = pytesseract.image_to_data(gray, output_type=pytesseract.Output.DICT)
    text = pytesseract.image_to_string(gray)
    boxes = []
    for i, word in enumerate(data["text"]):
        word = word.strip()
        if word:
            boxes.append({
                "text": word, "left": data["left"][i], "top": data["top"][i],
                "width": data["width"][i], "height": data["height"][i],
                "confidence": float(data["conf"][i]) if str(data["conf"][i]).replace("-", "").isdigit() else -1
            })
    confidences = [b["confidence"] for b in boxes if b["confidence"] >= 0]
    return {"text": text, "boxes": boxes,
            "mean_confidence": sum(confidences)/len(confidences)/100 if confidences else 0.0}
