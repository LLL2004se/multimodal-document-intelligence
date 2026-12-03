import json
from datetime import datetime, timezone
from app.database import connect
from app.services import reconciliation

def save_job(job_id, invoice, po, result, status="completed"):
    reconciliation = result.get("reconciliation") if result else None
    review = bool(reconciliation and reconciliation.get("requires_review"))
    with connect() as conn:
        conn.execute("""INSERT OR REPLACE INTO jobs
        (id,created_at,status,invoice_json,po_json,result_json,review_required)
        VALUES (?,?,?,?,?,?,?)""",
        (job_id, datetime.now(timezone.utc).isoformat(), status,
         invoice.model_dump_json(), po.model_dump_json() if po else None,
         json.dumps(result), int(review)))
        if review:
            conn.execute("INSERT INTO reviews(job_id,reason,created_at) VALUES(?,?,?)",
                (job_id, "Low confidence or reconciliation discrepancy", datetime.now(timezone.utc).isoformat()))

def get_job(job_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row: return None
    return dict(row)

def list_reviews():
    with connect() as conn:
        rows = conn.execute("""SELECT r.id,r.job_id,r.reason,r.resolved,r.created_at
        FROM reviews r ORDER BY r.id DESC""").fetchall()
    return [dict(x) for x in rows]

def resolve_review(review_id: int):
    with connect() as conn:
        cur = conn.execute("UPDATE reviews SET resolved=1 WHERE id=?", (review_id,))
    return cur.rowcount > 0
