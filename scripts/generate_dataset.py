"""Generate synthetic invoice/PO PDFs and a ground-truth JSONL file."""
from pathlib import Path
import json, random
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

OUT = Path("data/synthetic")
OUT.mkdir(parents=True, exist_ok=True)
random.seed(17)

def make_doc(path, kind, idx, mismatch=False):
    vendor = f"Northstar Supplies {idx%5+1}"
    qty = 10 + idx % 7
    price = round(12.5 + idx % 4, 2)
    if mismatch and kind == "invoice": price += 2
    subtotal = round(qty*price, 2)
    tax = round(subtotal*0.08, 2)
    total = round(subtotal+tax, 2)
    number = f"{'INV' if kind=='invoice' else 'PO'}-{idx:04d}"
    c = canvas.Canvas(str(path), pagesize=letter)
    c.setFont("Helvetica-Bold", 18); c.drawString(55, 740, "INVOICE" if kind=="invoice" else "PURCHASE ORDER")
    c.setFont("Helvetica", 11)
    lines = [f"Vendor: {vendor}", f"{'Invoice' if kind=='invoice' else 'Purchase Order'} Number: {number}",
             "Date: 2026-10-15", "Description          Quantity       Unit Price       Amount",
             f"Industrial Widget     {qty}             ${price:.2f}           ${subtotal:.2f}",
             f"Subtotal: ${subtotal:.2f}", f"Tax: ${tax:.2f}", f"Grand Total: ${total:.2f}"]
    y=690
    for line in lines: c.drawString(55,y,line); y-=30
    c.save()
    return {"document_type":kind,"document_number":number,"vendor_name":vendor,
            "quantity":qty,"unit_price":price,"subtotal":subtotal,"tax":tax,"total":total,
            "mismatch":mismatch}

def main():
    truth=[]
    for i in range(1,31):
        bad = i % 5 == 0
        for kind in ("purchase_order","invoice"):
            name=f"{kind}_{i:03d}.pdf"
            truth.append({"file":name,**make_doc(OUT/name,kind,i,bad)})
    (OUT/"ground_truth.json").write_text(json.dumps(truth,indent=2))
    print(f"Generated {len(truth)} PDFs in {OUT}")
if __name__=="__main__": main()
