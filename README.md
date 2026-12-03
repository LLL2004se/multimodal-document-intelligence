# Multimodal Document Intelligence System

An AI engineering portfolio project that extracts structured information from scanned invoices and purchase orders, reconciles the two documents deterministically, and routes uncertain or inconsistent cases to a human review queue.

## Capabilities

- PDF and image upload (PDF, PNG, JPG, TIFF)
- PDF page rendering with PyMuPDF
- OCR text and word bounding boxes with Tesseract
- OCR/regex baseline with typed Pydantic output
- Optional vision-language model (VLM) extraction for difficult layouts
- Deterministic arithmetic checks and invoice-to-PO reconciliation
- Human review queue and resolve endpoint
- SQLite job persistence, FastAPI, basic browser UI
- Synthetic PDF generator and repeatable OCR evaluation script
- Pytest suite and Docker setup

## Architecture

```text
PDF / image upload
       |
       v
Page rendering (PyMuPDF)
       |
       v
Image preprocessing + OCR (Tesseract)
       |
       v
Document classification + typed extraction
       |
       +---- confident OCR result ------------------+
       |                                             |
       +---- uncertain page -> optional VLM --------+
                                                     |
                                                     v
                       Deterministic arithmetic + PO reconciliation
                                                     |
                              +----------------------+------------------+
                              |                                         |
                         Consistent                                Uncertain / mismatch
                              |                                         |
                         JSON result                              Human review queue
                              |                                         |
                              +---------------- API / SQLite -----------+
```

## Requirements

- Python 3.11 recommended
- Tesseract OCR installed locally
- Optional OpenAI-compatible vision model API key for VLM route

### Install on Windows

Install Tesseract OCR and ensure `tesseract.exe` is on PATH. Then:

```cmd
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

If Tesseract is not on PATH, edit `.env` and set `TESSERACT_CMD` to the full path to `tesseract.exe`.

### Run

```cmd
uvicorn app.main:app --reload
```

Open:
- UI: http://127.0.0.1:8000
- Swagger API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health

### VLM configuration

The OCR route works without an LLM API key. To enable VLM fallback, set:

```env
VLM_ENABLED=true
OPENAI_API_KEY=your_key
VLM_MODEL=gpt-4o-mini
```

For a compatible provider, optionally set `OPENAI_BASE_URL`. VLM calls may incur provider charges. Keep API keys private and never commit `.env`.

## API

`POST /api/process` accepts multipart form data:
- `invoice_file` (required)
- `purchase_order_file` (optional)
- `extraction_mode`: `auto`, `ocr`, or `vlm`

Other endpoints:
- `GET /api/jobs/{job_id}`
- `GET /api/reviews`
- `POST /api/reviews/{review_id}/resolve`
- `GET /api/evaluation/summary`
- `GET /health`

Example with curl:

```bash
curl -X POST http://127.0.0.1:8000/api/process \
  -F "invoice_file=@invoice.pdf" \
  -F "purchase_order_file=@purchase_order.pdf" \
  -F "extraction_mode=auto"
```

## Generate synthetic data and evaluate

```cmd
python scripts/generate_dataset.py
python scripts/evaluate.py
```

This creates 60 synthetic PDF documents (30 invoices and 30 purchase orders) plus ground-truth labels. The evaluation script reports exact match for document number, vendor, and total. It is an initial baseline, not a real-world accuracy claim.

## Tests

```cmd
python -m pytest -v
```

## Important limitations

- Regex extraction is a baseline, not a general invoice parser. Real vendor layouts require layout-aware extraction and broader labeled data.
- Line-item OCR parsing is intentionally conservative; OCR may merge columns or lose spacing.
- VLM output must be validated and treated as untrusted. The project uses deterministic code for arithmetic and matching.
- Current VLM route processes up to five rendered pages per document.
- Confidence is a heuristic, not a calibrated probability.
- Review resolution is a simple status action; a production system should store reviewer identity, edits, and audit history.
- Uploaded documents are retained under `data/uploads`; define and enforce a retention/deletion policy before production.
- Add authentication, authorization, malware scanning, encryption at rest, rate limiting, and background job queue before handling sensitive business documents.

## Evaluation plan

Compare these variants on a held-out dataset:
1. OCR + regex baseline
2. VLM extraction
3. Selective OCR-to-VLM routing

Recommended metrics:
- Normalized field exact match
- Line-item precision/recall/F1
- Document-level accuracy
- Discrepancy detection precision/recall
- Review rate
- Cost per page
- p95 processing time

Split by vendor/template variants, not random pages, to avoid leakage. Keep the held-out set untouched during tuning.

## Suggested repository structure

```text
app/
  main.py
  config.py
  schemas.py
  database.py
  services/
    rendering.py
    ocr.py
    extraction.py
    vlm.py
    reconciliation.py
    storage.py
  templates/index.html
scripts/
  generate_dataset.py
  evaluate.py
tests/
  test_api.py
  test_extraction.py
  test_reconciliation.py
```

## Resume bullet (fill only with measured results)

Built a multimodal document intelligence pipeline for invoice and purchase-order extraction using OCR and vision-language model routing; implemented deterministic reconciliation, human review, and evaluation across [N] held-out documents, achieving [measured field accuracy] at [measured cost/page].
