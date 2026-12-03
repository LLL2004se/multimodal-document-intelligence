
from pathlib import Path
import pymupdf
from PIL import Image


def render_document(path: str, output_dir: str, dpi: int = 180) -> list[str]:
    """Render PDF pages or normalize an image into PNG pages."""

    src = Path(path)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    if src.suffix.lower() == ".pdf":
        doc = pymupdf.open(src)

        try:
            pages = []

            for i, page in enumerate(doc):
                pix = page.get_pixmap(
                    matrix=pymupdf.Matrix(dpi / 72, dpi / 72),
                    alpha=False,
                )

                target = out / f"page_{i + 1}.png"
                pix.save(target)
                pages.append(str(target))

            return pages

        finally:
            doc.close()

    image = Image.open(src).convert("RGB")
    target = out / "page_1.png"
    image.save(target)

    return [str(target)]
