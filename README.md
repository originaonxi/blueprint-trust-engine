# Blueprint Trust Engine

**The QA layer Attentive.ai needs — routes takeoffs by trust score instead of sending everything to manual review.**

## The Problem

Every construction blueprint takeoff goes through the same manual QA process: a human reviewer opens the file, inspects every polygon, checks scale annotations, verifies label consistency, and flags geometry errors. This takes 10-15 minutes per job regardless of quality.

70% of takeoffs are clean. They pass QA without changes. That's thousands of hours of human review spent rubber-stamping work that a machine can verify in seconds.

## What This Does

Blueprint Trust Engine runs 6 specialized AI agents on every takeoff, produces a trust score (0-100), and routes the job:

| Score | Route | Action |
|-------|-------|--------|
| 80-100 | AUTO-APPROVE | Skip QA entirely |
| 60-79 | QUICK REVIEW | 3-minute spot check |
| 0-59 | FULL QA | Complete manual review |

Result: **60-70% reduction in QA time** by only sending bad takeoffs to human reviewers.

## Architecture

```
INPUT: Blueprint PDF / SVG / Image / JSON
         |
AGENT 1: Ingestion Agent
  PyMuPDF + OpenCV + svgpathtools
  -> normalized image + extracted polygons + metadata
         |
AGENT 2: Geometry Validator
  Shapely + GEOS
  -> topology errors, gaps, overlaps, slivers
         |
AGENT 3: Scale & Legend Reasoner
  OCR + rule engine + Claude Vision
  -> scale confirmed/flagged, impossible values caught
         |
AGENT 4: Semantic Consistency Agent
  Claude Vision (multimodal)
  -> label conflicts, coverage gaps, scope mismatches
         |
AGENT 5: Confidence & Routing Orchestrator
  Aggregates all signals -> trust score 0-100
  -> AUTO-APPROVE / QUICK REVIEW / FULL QA
         |
AGENT 6: Active Learning Agent
  Captures corrections -> failure taxonomy
  -> retraining samples + pattern clusters
         |
OUTPUT: Trust Report + Routed for QA
         |
FRONTEND: Next.js + SVG Polygon Viewer
  Interactive audit panel + manager dashboard
```

## Demo: 3 Test Cases

| Case | Expected Score | Route | Issues |
|------|---------------|-------|--------|
| Clean (Oakwood Commercial Park) | ~92 | AUTO-APPROVE | 0 critical, minor only |
| Medium (Riverside Office Complex) | ~65 | QUICK REVIEW | Slivers, irrigation gap, overlaps |
| Ugly (Unknown Project scan) | ~35 | FULL QA | Self-intersection, floating curb, no scale, duplicates |

## Quick Start

```bash
# 1. Clone
git clone https://github.com/originaonxi/blueprint-trust-engine.git
cd blueprint-trust-engine

# 2. Backend setup
cd backend
pip3 install -r requirements.txt

# 3. Set your API key
export ANTHROPIC_API_KEY="your-key-here"

# 4. Generate demo data
python3 demo/generate_demo_data.py

# 5. Start backend
uvicorn main:app --reload --port 8000

# 6. Test demos (new terminal)
curl -s -X POST http://localhost:8000/api/jobs/demo/clean | python3 -m json.tool
curl -s -X POST http://localhost:8000/api/jobs/demo/medium | python3 -m json.tool
curl -s -X POST http://localhost:8000/api/jobs/demo/ugly | python3 -m json.tool

# 7. Check dashboard
curl -s http://localhost:8000/api/dashboard | python3 -m json.tool

# 8. Frontend
cd ../frontend
npm install
npm run dev

# 9. Open http://localhost:3000
```

## Agent Details

**Ingestion Agent** — Accepts PDF, SVG, PNG, JPEG, and JSON takeoff files. Extracts polygons, text blocks, and metadata. Renders images to base64 for Claude Vision analysis. Normalizes coordinate systems across formats.

**Geometry Validator** — Pure computational geometry using Shapely/GEOS. Detects self-intersecting polygons, tiny slivers (aspect ratio > 20:1), overlapping regions (> 5% intersection), and gaps between adjacent polygons (< 5px). Each issue gets an auto-fix suggestion.

**Scale & Legend Reasoner** — Regex-based scale detection (1"=20', 1:100, etc.) plus domain priors for impossible values (parking stall > 264 sq ft, roof < 400 sq ft). Falls back to Claude Vision for images without text-based scale annotations.

**Semantic Consistency Agent** — Rule engine catches irrigation-without-planting-beds and curb-without-pavement. Claude Vision analyzes the full polygon set for label conflicts, coverage gaps, and scope mismatches.

**Confidence & Routing Orchestrator** — Weighted scoring: critical issues (-15), warnings (-5), info (-1), missing scale (-10). Thresholds: >= 80 auto-approve, >= 60 quick review, < 60 full QA. Generates plain-English summary and identifies top 3 hotspots.

**Active Learning Agent** — Records human corrections with a 6-category failure taxonomy (scale, topology, class_mismatch, missing_object, duplicate_region, sliver). Tracks patterns across jobs and generates retraining priority reports.

## Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python FastAPI |
| Geometry | Shapely + GEOS |
| Vision/AI | Claude Vision API (claude-sonnet-4) |
| OCR | pytesseract + PyMuPDF |
| Frontend | Next.js 15 + TypeScript |
| Visualization | SVG polygon viewer |
| Storage | SQLite (PostGIS-ready schema) |

## What's Next

- **PostGIS** — Migrate from SQLite for spatial indexing and GIS queries
- **Local VLM** — Qwen2-VL for on-prem deployments (no API dependency)
- **Temporal Workflows** — Replace in-process pipeline with durable workflow orchestration
- **Webhook Integration** — Push results to Slack/Teams when jobs complete
- **Batch Processing** — Process entire plan sets (50+ sheets) in parallel
- **Custom Rules Engine** — Per-client QA rules (e.g., "parking stalls must be 9x18 in California")

---

**Author:** Anmol Chaudhary — CTO @ Aonxi, Ex-Meta, Ex-Apple
