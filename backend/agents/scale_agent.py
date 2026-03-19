"""
Agent 3: Scale & Legend Reasoner Agent
Detects scale text, validates measurements, flags impossible values.
Uses OCR + rule engine + Claude Vision for complex cases.
"""

from __future__ import annotations
import re
import time
import uuid
import anthropic
from config import ANTHROPIC_API_KEY
from models.schemas import (
    AgentResult, GeometryIssue, IssueType, IssueSeverity, ScaleAnalysis
)

DOMAIN_PRIORS = {
    "parking_stall_width_ft": (7, 12),
    "parking_stall_depth_ft": (16, 22),
    "driveway_width_ft": (8, 30),
    "sidewalk_width_ft": (3, 12),
    "single_family_lot_sqft": (3000, 50000),
    "commercial_lot_sqft": (5000, 500000),
    "roof_min_sqft": (400, 50000),
    "lawn_area_sqft": (100, 200000),
}

SCALE_PATTERNS = [
    (r'1\s*["\u201c]?\s*=\s*(\d+)\s*[\'\u2019]', "1_inch_to_feet"),
    (r'1\s*:\s*(\d+)', "ratio"),
    (r'scale\s*[=:]\s*1\s*["\u201c]?\s*=\s*(\d+)', "scale_equals"),
    (r'(\d+)\s*[\'\u2019]\s*=\s*1\s*["\u201c]?', "feet_to_inch"),
]


class ScaleAgent:

    def __init__(self):
        self.client = None
        if ANTHROPIC_API_KEY:
            self.client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    def analyze(self, ingestion_result: dict) -> AgentResult:
        start = time.time()
        issues = []

        text_blocks = ingestion_result.get("text_blocks", [])
        scale_candidates = ingestion_result.get("scale_candidates", [])
        polygons = ingestion_result.get("polygons", [])
        image_b64 = ingestion_result.get("image_base64")

        scale_analysis = self._detect_scale(text_blocks, scale_candidates)

        measurement_issues = self._check_measurements(polygons, scale_analysis)
        issues.extend(measurement_issues)

        if image_b64 and len(scale_candidates) == 0 and self.client:
            claude_issues = self._claude_scale_analysis(image_b64, polygons)
            issues.extend(claude_issues)
            if not scale_analysis.scale_text_found:
                scale_analysis.anomalies.append(
                    "No scale annotation found in text - Claude Vision analysis applied"
                )

        ms = int((time.time() - start) * 1000)
        return AgentResult(
            agent_name="ScaleReasonerAgent",
            success=True,
            issues=issues,
            metadata={"scale_analysis": scale_analysis.dict()},
            processing_time_ms=ms,
        )

    def _detect_scale(self, text_blocks: list, candidates: list) -> ScaleAnalysis:
        analysis = ScaleAnalysis()

        all_text = " ".join(
            b.get("text", "") for b in text_blocks
        ) + " ".join(c.get("text", "") for c in candidates)

        for pattern, scale_type in SCALE_PATTERNS:
            match = re.search(pattern, all_text, re.IGNORECASE)
            if match:
                analysis.scale_text_found = True
                analysis.detected_scale = match.group(0)
                analysis.scale_confidence = 0.85
                break

        if not analysis.scale_text_found:
            analysis.anomalies.append("No explicit scale annotation detected")
            analysis.scale_confidence = 0.2

        return analysis

    def _check_measurements(self, polygons: list, scale: ScaleAnalysis) -> list:
        issues = []
        for poly in polygons:
            area = poly.get("area", 0)
            label = poly.get("label", "").lower()

            if area <= 0:
                continue

            area_sqft = area
            if scale.scale_text_found and scale.detected_scale:
                match = re.search(r'(\d+)', scale.detected_scale)
                if match:
                    scale_factor = float(match.group(1))
                    area_sqft = area * (scale_factor ** 2) / 144

            checks = []
            if "parking" in label or "stall" in label:
                min_sf, max_sf = DOMAIN_PRIORS["parking_stall_width_ft"]
                if area_sqft < min_sf * 16 or area_sqft > max_sf * 22:
                    checks.append(f"parking stall area {area_sqft:.0f} sq ft (expected 112-264 sq ft)")

            elif "driveway" in label or "drive" in label:
                if area_sqft > 50000:
                    checks.append(f"driveway area {area_sqft:.0f} sq ft seems impossibly large")

            elif "roof" in label:
                min_sf, max_sf = DOMAIN_PRIORS["roof_min_sqft"]
                if area_sqft < min_sf:
                    checks.append(f"roof area {area_sqft:.0f} sq ft below minimum residential ({min_sf} sq ft)")
                elif area_sqft > max_sf:
                    checks.append(f"roof area {area_sqft:.0f} sq ft exceeds maximum expected ({max_sf} sq ft)")

            for check in checks:
                issues.append(GeometryIssue(
                    issue_id=str(uuid.uuid4())[:8],
                    type=IssueType.SCALE,
                    severity=IssueSeverity.CRITICAL,
                    description=f"Impossible measurement: {check}",
                    polygon_ids=[poly.get("id", "")],
                    fix_suggestion="Verify scale annotation and recalculate, or check coordinate system",
                ))

        return issues

    def _claude_scale_analysis(self, image_b64: str, polygons: list) -> list:
        try:
            msg = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=800,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": image_b64,
                            }
                        },
                        {
                            "type": "text",
                            "text": """Analyze this construction blueprint/takeoff image.

Look for:
1. Scale annotations (1"=20', 1:100, etc.)
2. Legend or title block
3. Any obvious measurement inconsistencies

Reply in this exact format:
SCALE: [found scale text, or "not found"]
LEGEND: [describe legend if present, or "none"]
ISSUES: [list any obvious scale/measurement problems, or "none"]
CONFIDENCE: [high/medium/low]"""
                        }
                    ]
                }]
            )

            text = msg.content[0].text
            issues = []

            if "ISSUES:" in text:
                issues_text = text.split("ISSUES:")[1].split("\n")[0].strip()
                if issues_text.lower() not in ("none", "none detected", "no issues"):
                    issues.append(GeometryIssue(
                        issue_id=str(uuid.uuid4())[:8],
                        type=IssueType.SCALE,
                        severity=IssueSeverity.WARNING,
                        description=f"Claude Vision scale analysis: {issues_text}",
                        polygon_ids=[],
                        fix_suggestion="Review scale annotation manually",
                    ))

            return issues
        except Exception:
            return []
