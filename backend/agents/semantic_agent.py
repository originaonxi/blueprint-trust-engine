"""
Agent 4: Semantic Consistency Agent
Uses Claude Vision to check label consistency.
Cross-references labels, geometry, and scope notes.
"""

from __future__ import annotations
import json
import time
import uuid
import anthropic
from config import ANTHROPIC_API_KEY
from models.schemas import (
    AgentResult, GeometryIssue, IssueType, IssueSeverity, SemanticAnalysis
)


class SemanticAgent:

    def __init__(self):
        self.client = None
        if ANTHROPIC_API_KEY:
            self.client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    def analyze(self, ingestion_result: dict) -> AgentResult:
        start = time.time()
        issues = []

        polygons = ingestion_result.get("polygons", [])
        text_blocks = ingestion_result.get("text_blocks", [])
        image_b64 = ingestion_result.get("image_base64")

        rule_issues = self._rule_based_checks(polygons)
        issues.extend(rule_issues)

        semantic_analysis = SemanticAnalysis()
        if (image_b64 or polygons) and self.client:
            semantic_analysis = self._claude_semantic_analysis(
                polygons, text_blocks, image_b64
            )

            for conflict in semantic_analysis.label_conflicts:
                issues.append(GeometryIssue(
                    issue_id=str(uuid.uuid4())[:8],
                    type=IssueType.SEMANTIC,
                    severity=IssueSeverity.WARNING,
                    description=f"Label conflict: {conflict}",
                    polygon_ids=[],
                    fix_suggestion="Review and correct polygon labels against legend",
                ))

            for gap in semantic_analysis.coverage_gaps:
                issues.append(GeometryIssue(
                    issue_id=str(uuid.uuid4())[:8],
                    type=IssueType.SEMANTIC,
                    severity=IssueSeverity.WARNING,
                    description=f"Coverage gap: {gap}",
                    polygon_ids=[],
                    fix_suggestion="Check for missing polygons in this area",
                ))

        ms = int((time.time() - start) * 1000)
        return AgentResult(
            agent_name="SemanticConsistencyAgent",
            success=True,
            issues=issues,
            metadata={"semantic_analysis": semantic_analysis.dict()},
            processing_time_ms=ms,
        )

    def _rule_based_checks(self, polygons: list) -> list:
        issues = []
        labels = [p.get("label", "").lower() for p in polygons]

        has_irrigation = any("irrigat" in l for l in labels)
        has_planting = any(any(w in l for w in ["plant", "bed", "lawn", "grass", "turf"]) for l in labels)
        if has_irrigation and not has_planting:
            issues.append(GeometryIssue(
                issue_id=str(uuid.uuid4())[:8],
                type=IssueType.SEMANTIC,
                severity=IssueSeverity.WARNING,
                description="Irrigation zones detected but no corresponding planting beds - possible missing polygons",
                polygon_ids=[p.get("id", "") for p in polygons if "irrigat" in p.get("label", "").lower()],
                fix_suggestion="Add planting bed polygons or verify irrigation label is correct",
            ))

        has_curb = any("curb" in l for l in labels)
        has_paving = any(any(w in l for w in ["asphalt", "concrete", "pavement", "paving", "parking"]) for l in labels)
        if has_curb and not has_paving:
            issues.append(GeometryIssue(
                issue_id=str(uuid.uuid4())[:8],
                type=IssueType.SEMANTIC,
                severity=IssueSeverity.INFO,
                description="Curb polygon detected but no adjacent paved surface - floating curb",
                polygon_ids=[p.get("id", "") for p in polygons if "curb" in p.get("label", "").lower()],
                fix_suggestion="Verify curb is adjacent to paved surface",
            ))

        seen = {}
        for p in polygons:
            label = p.get("label", "")
            if label in seen:
                seen[label].append(p.get("id", ""))
            else:
                seen[label] = [p.get("id", "")]

        for label, ids in seen.items():
            if len(ids) > 5 and label not in ("", "unknown"):
                issues.append(GeometryIssue(
                    issue_id=str(uuid.uuid4())[:8],
                    type=IssueType.SEMANTIC,
                    severity=IssueSeverity.INFO,
                    description=f"Label '{label}' appears {len(ids)} times - verify these are all correctly classified",
                    polygon_ids=ids[:5],
                    fix_suggestion="Review if all polygons with this label are correctly typed",
                ))

        return issues

    def _claude_semantic_analysis(
        self, polygons: list, text_blocks: list, image_b64: str
    ) -> SemanticAnalysis:
        poly_summary = json.dumps([
            {
                "id": p.get("id"),
                "label": p.get("label"),
                "area": p.get("area", 0),
            }
            for p in polygons[:30]
        ], indent=2)

        text_summary = " | ".join(
            b.get("text", "") for b in text_blocks[:20]
        )

        content = []

        if image_b64:
            content.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": image_b64,
                }
            })

        content.append({
            "type": "text",
            "text": f"""You are a QA reviewer for construction blueprint takeoffs.

Polygon data:
{poly_summary}

Text found on blueprint:
{text_summary}

Check for:
1. Label conflicts (wrong category assigned to region)
2. Coverage gaps (areas that should have polygons but don't)
3. Scope mismatches (polygons not matching project description)

Return JSON only:
{{
  "label_conflicts": ["description of conflict 1", ...],
  "coverage_gaps": ["description of gap 1", ...],
  "scope_mismatches": ["description of mismatch 1", ...],
  "summary": "2 sentence plain English summary of semantic issues found"
}}

If no issues found, return empty arrays. Return ONLY JSON."""
        })

        try:
            msg = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=1000,
                messages=[{"role": "user", "content": content}]
            )
            text = msg.content[0].text.strip()
            if "```" in text:
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            data = json.loads(text.strip())
            return SemanticAnalysis(**data)
        except Exception:
            return SemanticAnalysis(
                claude_summary="Semantic analysis could not be completed"
            )
