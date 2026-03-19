"""
SQLite storage for jobs, reports, and corrections.
PostGIS-ready schema design.
"""

import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, List

DB_PATH = "blueprint_trust.db"

def init_db():
    """Initialize database tables."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            filename TEXT,
            status TEXT DEFAULT 'pending',
            progress INTEGER DEFAULT 0,
            created_at TEXT,
            completed_at TEXT,
            trust_report TEXT,
            file_path TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS corrections (
            correction_id TEXT PRIMARY KEY,
            job_id TEXT,
            polygon_id TEXT,
            correction_type TEXT,
            original_value TEXT,
            corrected_value TEXT,
            notes TEXT,
            created_at TEXT,
            FOREIGN KEY (job_id) REFERENCES jobs (job_id)
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS failure_patterns (
            pattern_id TEXT PRIMARY KEY,
            pattern_type TEXT,
            description TEXT,
            occurrence_count INTEGER DEFAULT 1,
            example_job_ids TEXT,
            created_at TEXT,
            updated_at TEXT
        )
    """)

    conn.commit()
    conn.close()

def create_job(filename: str, file_path: str) -> str:
    job_id = str(uuid.uuid4())[:8]
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (job_id, filename, "pending", 0, datetime.now().isoformat(), None, None, file_path)
    )
    conn.commit()
    conn.close()
    return job_id

def update_job(job_id: str, status: str, progress: int, trust_report=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    report_json = json.dumps(trust_report) if trust_report else None
    completed = datetime.now().isoformat() if status == "complete" else None
    c.execute(
        "UPDATE jobs SET status=?, progress=?, trust_report=?, completed_at=? WHERE job_id=?",
        (status, progress, report_json, completed, job_id)
    )
    conn.commit()
    conn.close()

def get_job(job_id: str) -> Optional[dict]:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,))
    row = c.fetchone()
    conn.close()
    if not row:
        return None
    keys = ["job_id", "filename", "status", "progress", "created_at", "completed_at", "trust_report", "file_path"]
    result = dict(zip(keys, row))
    if result["trust_report"]:
        result["trust_report"] = json.loads(result["trust_report"])
    return result

def get_all_jobs() -> List[dict]:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT 50")
    rows = c.fetchall()
    conn.close()
    keys = ["job_id", "filename", "status", "progress", "created_at", "completed_at", "trust_report", "file_path"]
    results = []
    for row in rows:
        d = dict(zip(keys, row))
        if d["trust_report"]:
            d["trust_report"] = json.loads(d["trust_report"])
        results.append(d)
    return results

def save_correction(correction_data: dict):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO corrections VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            str(uuid.uuid4())[:8],
            correction_data["job_id"],
            correction_data["polygon_id"],
            correction_data["correction_type"],
            correction_data["original_value"],
            correction_data["corrected_value"],
            correction_data.get("notes", ""),
            datetime.now().isoformat()
        )
    )
    conn.commit()
    conn.close()

def get_dashboard_stats() -> dict:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute("SELECT COUNT(*) FROM jobs WHERE status='complete'")
    total = c.fetchone()[0]

    c.execute("SELECT trust_report FROM jobs WHERE status='complete' AND trust_report IS NOT NULL")
    reports = [json.loads(r[0]) for r in c.fetchall()]

    conn.close()

    auto = sum(1 for r in reports if r.get("qa_route") == "auto_approve")
    quick = sum(1 for r in reports if r.get("qa_route") == "quick_review")
    full = sum(1 for r in reports if r.get("qa_route") == "full_qa")
    avg_score = sum(r.get("trust_score", 0) for r in reports) / len(reports) if reports else 0
    total_saved = sum(r.get("estimated_savings_minutes", 0) for r in reports)

    return {
        "total_jobs": total,
        "auto_approved": auto,
        "quick_review": quick,
        "full_qa": full,
        "avg_trust_score": round(avg_score, 1),
        "total_minutes_saved": round(total_saved, 1),
        "auto_approval_rate": round(auto / total * 100, 1) if total > 0 else 0,
        "top_failure_modes": [],
    }
