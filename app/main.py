from pathlib import Path
from uuid import uuid4
import json, shutil, traceback
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from app.config import settings
from app.database import init_db
from app.schemas import ProcessResponse
from app.services.extraction import extract_document, map_field_evidence
from app.services.rendering import render_document
from app.services.vlm import extract_with_vlm
from app.services.reconciliation import reconcile
from app.services.storage import save_job, get_job, list_reviews, resolve_review
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="OCR/VLM invoice and purchase-order intelligence with deterministic reconciliation.",
    lifespan=lifespan,
)

Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
@app.get("/", response_class=HTMLResponse)
def home():
    return (Path(__file__).parent/"templates"/"index.html").read_text(encoding="utf-8")

@app.get("/health")
def health(): return {"status": "ok", "service": settings.app_name}

def store_upload(upload: UploadFile, job_dir: Path) -> Path:
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}:
        raise HTTPException(400, "Only PDF and common image files are supported.")
    target = job_dir / f"{uuid4().hex}{suffix}"
    size = 0
    with target.open("wb") as out:
        while chunk := upload.file.read(1024*1024):
            size += len(chunk)
            if size > settings.max_upload_mb*1024*1024:
                target.unlink(missing_ok=True)
                raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB limit.")
            out.write(chunk)
    return target

@app.post("/api/process", response_model=ProcessResponse)
def process_documents(invoice_file: UploadFile = File(...),
                      purchase_order_file: UploadFile | None = File(None),
                      extraction_mode: str = "auto"):
    if extraction_mode not in {"auto", "ocr", "vlm"}:
        raise HTTPException(400, "extraction_mode must be auto, ocr, or vlm.")
    job_id = uuid4().hex
    job_dir = Path(settings.upload_dir)/job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    try:
        invoice_path = store_upload(invoice_file, job_dir)
        po_path = store_upload(purchase_order_file, job_dir) if purchase_order_file else None
        invoice, invoice_text, invoice_boxes = extract_document(
            str(invoice_path), str(job_dir/"invoice_pages")
        )

        if po_path:
            po, po_text, po_boxes = extract_document(
                str(po_path), str(job_dir/"po_pages")
            )
        else:
            po = None
            po_text = ""
            po_boxes = []

        # Auto route: VLM only when OCR baseline is uncertain. OCR remains usable without API credentials.
        if extraction_mode == "vlm" or (extraction_mode == "auto" and settings.vlm_enabled and invoice.confidence < settings.review_confidence_threshold):
            pages = render_document(str(invoice_path), str(job_dir/"vlm_pages"))
            invoice = extract_with_vlm(pages)
        if po and (extraction_mode == "vlm" or (extraction_mode == "auto" and settings.vlm_enabled and po.confidence < settings.review_confidence_threshold)):
            pages = render_document(str(po_path), str(job_dir/"po_vlm_pages"))
            po = extract_with_vlm(pages)

        reconciliation = reconcile(invoice, po)
        invoice_field_evidence = map_field_evidence(
            invoice, invoice_boxes
        )

        purchase_order_field_evidence = (
            map_field_evidence(po, po_boxes) if po else []
        )
        invoice_evidence = [
            {
                "page_number": page["page"],
                "words": page["words"]
            }
            for page in invoice_boxes
        ]



        purchase_order_evidence = [
            {
                "page_number": page["page"],
                "words": page["words"]
            }
            for page in po_boxes
        ]

        result = {
            "job_id": job_id,
            "invoice": invoice.model_dump(),
            "purchase_order": po.model_dump() if po else None,
            "reconciliation": reconciliation.model_dump() if reconciliation else None,
            "invoice_evidence": invoice_evidence,
            "purchase_order_evidence": purchase_order_evidence,
            "invoice_field_evidence": [
                item.model_dump() for item in invoice_field_evidence
            ],
            "purchase_order_field_evidence": [
                item.model_dump() for item in purchase_order_field_evidence
            ]
        }
        save_job(job_id, invoice, po, result)
        status = "review_required" if reconciliation and reconciliation.requires_review else "completed"
        return ProcessResponse(
            job_id=job_id,
            invoice=invoice,
            purchase_order=po,
            reconciliation=reconciliation,
            status=status,
            invoice_evidence=invoice_evidence,
            purchase_order_evidence=purchase_order_evidence,
            invoice_field_evidence=invoice_field_evidence,
            purchase_order_field_evidence=purchase_order_field_evidence
        )
    except HTTPException:
        raise
    except Exception as exc:
        traceback.print_exc()
        raise HTTPException(500, f"Processing failed: {type(exc).__name__}: {exc}")
    finally:
        # Keep uploaded files for reproducibility; configure retention/deletion for production.
        pass

@app.get("/api/jobs/{job_id}")
def job_detail(job_id: str):
    job = get_job(job_id)
    if not job: raise HTTPException(404, "Job not found.")
    return {"id": job["id"], "created_at": job["created_at"], "status": job["status"],
            "result": json.loads(job["result_json"]), "review_required": bool(job["review_required"])}

@app.get("/api/reviews")
def reviews(): return list_reviews()

@app.post("/api/reviews/{review_id}/resolve")
def resolve(review_id: int):
    if not resolve_review(review_id): raise HTTPException(404, "Review item not found.")
    return {"resolved": True, "review_id": review_id}

@app.get("/api/evaluation/summary")
def evaluation_summary():
    path = Path("evaluation/results.json")
    if not path.exists(): return {"message": "Run `python scripts/evaluate.py` to generate evaluation results."}
    return json.loads(path.read_text())
