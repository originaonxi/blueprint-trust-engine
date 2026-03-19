"""
Blueprint Trust Engine - FastAPI Backend
6-agent pipeline for construction takeoff QA.
"""

from __future__ import annotations
import os
import uuid
import asyncio
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import UPLOAD_DIR
from models.schemas import JobStatus, CorrectionInput, TrustReport
from storage.database import (
    init_db, create_job, update_job, get_job,
    get_all_jobs, get_dashboard_stats, save_correction
)
from agents.ingestion_agent import IngestionAgent
from agents.geometry_agent import GeometryAgent
from agents.scale_agent import ScaleAgent
from agents.semantic_agent import SemanticAgent
from agents.orchestrator_agent import OrchestratorAgent
from agents.feedback_agent import FeedbackAgent

app = FastAPI(
    title="Blueprint Trust Engine",
    description="6-agent QA system for construction takeoffs",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(UPLOAD_DIR, exist_ok=True)
init_db()

ingestion = IngestionAgent()
geometry = GeometryAgent()
scale = ScaleAgent()
semantic = SemanticAgent()
orchestrator = OrchestratorAgent()
feedback = FeedbackAgent()


async def run_pipeline(job_id: str, file_path: str):
    """Run the full 6-agent pipeline asynchronously."""
    try:
        update_job(job_id, "processing", 10)

        # Agent 1: Ingestion
        ingestion_result = ingestion.process(file_path)
        update_job(job_id, "processing", 25)

        # Agent 2: Geometry validation
        geometry_result = geometry.validate(ingestion_result)
        update_job(job_id, "processing", 45)

        # Agent 3: Scale analysis
        scale_result = scale.analyze(ingestion_result)
        update_job(job_id, "processing", 60)

        # Agent 4: Semantic consistency
        semantic_result = semantic.analyze(ingestion_result)
        update_job(job_id, "processing", 80)

        # Agent 5: Orchestrator - trust score + routing
        filename = Path(file_path).name
        trust_report = orchestrator.orchestrate(
            job_id=job_id,
            filename=filename,
            agent_results=[geometry_result, scale_result, semantic_result],
        )
        update_job(job_id, "processing", 95)

        # Save report
        update_job(job_id, "complete", 100, trust_report.dict())

    except Exception as e:
        update_job(job_id, "error", 0)
        raise


@app.post("/api/jobs/upload")
async def upload_blueprint(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    """Upload a blueprint file and start processing."""
    file_path = f"{UPLOAD_DIR}/{uuid.uuid4()}_{file.filename}"
    with open(file_path, "wb") as f:
        content = await file.read()
        f.write(content)

    job_id = create_job(file.filename, file_path)
    background_tasks.add_task(run_pipeline, job_id, file_path)

    return {"job_id": job_id, "status": "processing"}


@app.post("/api/jobs/demo/{demo_type}")
async def run_demo(demo_type: str, background_tasks: BackgroundTasks):
    """Run a demo job (clean/medium/ugly)."""
    demo_files = {
        "clean": "demo/demo_blueprints/clean_takeoff.json",
        "medium": "demo/demo_blueprints/medium_takeoff.json",
        "ugly": "demo/demo_blueprints/ugly_takeoff.json",
    }

    if demo_type not in demo_files:
        raise HTTPException(status_code=400, detail="Invalid demo type")

    file_path = demo_files[demo_type]
    if not os.path.exists(file_path):
        raise HTTPException(
            status_code=404,
            detail=f"Demo file not found. Run: python demo/generate_demo_data.py"
        )

    job_id = create_job(f"{demo_type}_demo.json", file_path)
    background_tasks.add_task(run_pipeline, job_id, file_path)

    return {"job_id": job_id, "demo_type": demo_type}


@app.get("/api/jobs/{job_id}")
async def get_job_status(job_id: str):
    """Get job status and trust report."""
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.get("/api/jobs")
async def list_jobs():
    """List all jobs."""
    return get_all_jobs()


@app.post("/api/corrections")
async def submit_correction(correction: CorrectionInput):
    """Submit a human correction for active learning."""
    result = feedback.record_correction(correction.dict())
    return result


@app.get("/api/dashboard")
async def get_dashboard():
    """Get dashboard statistics."""
    stats = get_dashboard_stats()
    retraining = feedback.get_retraining_report()
    return {**stats, "retraining": retraining}


@app.get("/health")
async def health():
    return {"status": "ok", "agents": 6}
