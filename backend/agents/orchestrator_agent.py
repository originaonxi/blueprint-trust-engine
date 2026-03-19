"""
Agent 5: Confidence & Routing Orchestrator
Aggregates all agent results into a trust score.
Routes to AUTO-APPROVE / QUICK REVIEW / FULL QA.
"""

from __future__ import annotations
import time
import uuid
import anthropic
from typing import List
from config import ANTHROPIC_API_KEY
from models.schemas import (
    AgentResult, TrustReport, QARoute, GeometryIssue, IssueSeverity
)

WEIGHTS = {
    "critical_issue": -15,
    "warning_issue": -5,
    "info_issue": -1,
    "no_scale_found": -10,
    "scale_anomaly": -8,
    "semantic_conflict": -7,
}

THRESHOLDS = {
    "auto_approve": 80,
    "quick_review": 60,
}

QA_TIME = {
    QARoute.AUTO_APPROVE: 0,
    QARoute.QUICK_REVIEW: 3,
    QARoute.FULL_QA: 15,
}
MANUAL_QA_TIME = 15


class OrchestratorAgent:

    def __init__(self):
        self.client = None
        if ANTHROPIC_API_KEY:
            self.client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    def orchestrate(
        self,
        job_id: str,
        filename: str,
        agent_results: List[AgentResult],
    ) -> TrustReport:
        all_issues = []
        for result in agent_results:
            all_issues.extend(result.issues)

        score = 100
        for issue in all_issues:
            if issue.severity == IssueSeverity.CRITICAL:
                score += WEIGHTS["critical_issue"]
            elif issue.severity == IssueSeverity.WARNING:
                score += WEIGHTS["warning_issue"]
            else:
                score += WEIGHTS["info_issue"]

        for result in agent_results:
            meta = result.metadata
            if result.agent_name == "ScaleReasonerAgent":
                sa = meta.get("scale_analysis", {})
                if not sa.get("scale_text_found"):
                    score += WEIGHTS["no_scale_found"]
                for _ in sa.get("anomalies", []):
                    score += WEIGHTS["scale_anomaly"]

        score = max(0, min(100, score))

        if score >= THRESHOLDS["auto_approve"]:
            route = QARoute.AUTO_APPROVE
        elif score >= THRESHOLDS["quick_review"]:
            route = QARoute.QUICK_REVIEW
        else:
            route = QARoute.FULL_QA

        critical = sum(1 for i in all_issues if i.severity == IssueSeverity.CRITICAL)
        warnings = sum(1 for i in all_issues if i.severity == IssueSeverity.WARNING)

        sorted_issues = sorted(
            all_issues,
            key=lambda x: (
                0 if x.severity == IssueSeverity.CRITICAL else
                1 if x.severity == IssueSeverity.WARNING else 2
            )
        )
        hotspots = [
            {
                "issue_id": i.issue_id,
                "description": i.description[:100],
                "severity": i.severity,
                "polygon_ids": i.polygon_ids[:2],
                "fix": i.fix_suggestion[:80],
            }
            for i in sorted_issues[:3]
        ]

        review_time = QA_TIME[route]
        savings = max(0, MANUAL_QA_TIME - review_time)

        summary = self._generate_summary(
            score, route, all_issues, critical, warnings, filename
        )

        return TrustReport(
            job_id=job_id,
            filename=filename,
            trust_score=score,
            qa_route=route,
            total_issues=len(all_issues),
            critical_issues=critical,
            warning_issues=warnings,
            geometry_issues=all_issues,
            agent_results=agent_results,
            estimated_review_minutes=review_time,
            estimated_savings_minutes=savings,
            plain_english_summary=summary,
            hotspots=hotspots,
        )

    def _generate_summary(
        self, score, route, issues, critical, warnings, filename
    ) -> str:
        if route == QARoute.AUTO_APPROVE:
            return (
                f"Trust score {score}/100 - this takeoff looks clean. "
                f"Found {len(issues)} minor issues, none blocking. "
                f"Recommended for auto-approval."
            )
        elif route == QARoute.QUICK_REVIEW:
            top = issues[0].description[:80] if issues else "minor geometry issues"
            return (
                f"Trust score {score}/100 - quick review recommended. "
                f"{critical} critical and {warnings} warnings detected. "
                f"Primary concern: {top}. Estimated 3-minute review."
            )
        else:
            return (
                f"Trust score {score}/100 - full QA required. "
                f"{critical} critical issues detected including geometry errors and/or scale anomalies. "
                f"Do not approve without manual review."
            )
