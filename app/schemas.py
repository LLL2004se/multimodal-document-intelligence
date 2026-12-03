
from pydantic import BaseModel, Field
from typing import Literal


class LineItem(BaseModel):
    description: str = ""
    quantity: float = 0
    unit_price: float = 0
    amount: float = 0
    sku: str | None = None


class DocumentData(BaseModel):
    document_type: Literal["invoice", "purchase_order", "unknown"] = "unknown"
    document_number: str | None = None
    vendor_name: str | None = None
    buyer_name: str | None = None
    document_date: str | None = None
    currency: str = "USD"
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    confidence: float = 0.0
    extraction_method: str = "ocr_regex"
    warnings: list[str] = Field(default_factory=list)


class OCRWord(BaseModel):
    text: str
    left: int
    top: int
    width: int
    height: int
    confidence: float = -1


class PageEvidence(BaseModel):
    page_number: int
    words: list[OCRWord] = Field(default_factory=list)

class FieldEvidence(BaseModel):
    field_name: str
    field_value: str
    page_number: int
    words: list[OCRWord] = Field(default_factory=list)
    mean_confidence: float = 0.0

class Discrepancy(BaseModel):
    code: str
    severity: Literal["low", "medium", "high"]
    message: str


class ReconciliationResult(BaseModel):
    matched: bool
    discrepancies: list[Discrepancy]
    invoice_total: float | None
    po_total: float | None
    requires_review: bool


class ProcessResponse(BaseModel):
    job_id: str
    invoice: DocumentData
    purchase_order: DocumentData | None = None
    reconciliation: ReconciliationResult | None = None
    status: str
    invoice_evidence: list[PageEvidence] = Field(default_factory=list)
    purchase_order_evidence: list[PageEvidence] = Field(default_factory=list)
    invoice_field_evidence: list[FieldEvidence] = Field(default_factory=list)
    purchase_order_field_evidence: list[FieldEvidence] = Field(default_factory=list)
