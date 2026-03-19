"""
Agent 6: Active Learning & Feedback Agent
Captures human corrections and builds failure taxonomy.
"""

from __future__ import annotations
import json
import time
import uuid
from collections import Counter
from storage.database import save_correction, get_all_jobs

FAILURE_TAXONOMY = {
    "scale": "Scale/unit error - model misread scale annotation",
    "topology": "Topology error - self-intersection or gap in boundary",
    "class_mismatch": "Classification error - wrong label assigned to region",
    "missing_object": "Missing detection - polygon not drawn for visible feature",
    "duplicate_region": "Duplicate region - same area traced twice",
    "sliver": "Sliver artifact - digitizing error creating tiny polygon",
}


class FeedbackAgent:

    def record_correction(self, correction: dict) -> dict:
        correction_type = correction.get("correction_type", "unknown")
        taxonomy_label = FAILURE_TAXONOMY.get(correction_type, "Other error type")

        correction["taxonomy_label"] = taxonomy_label
        correction["retraining_value"] = self._score_retraining_value(correction)

        save_correction(correction)

        patterns = self._analyze_patterns()

        return {
            "recorded": True,
            "correction_id": str(uuid.uuid4())[:8],
            "taxonomy_label": taxonomy_label,
            "retraining_value": correction["retraining_value"],
            "pattern_insights": patterns,
        }

    def _score_retraining_value(self, correction: dict) -> str:
        correction_type = correction.get("correction_type", "")
        high_value = ["scale", "class_mismatch", "missing_object"]
        if correction_type in high_value:
            return "high"
        elif correction_type in ["topology", "duplicate_region"]:
            return "medium"
        return "low"

    def _analyze_patterns(self) -> list:
        jobs = get_all_jobs()
        all_issues = []

        for job in jobs:
            report = job.get("trust_report", {})
            if report:
                for issue in report.get("geometry_issues", []):
                    all_issues.append(issue.get("type", "unknown"))

        if not all_issues:
            return []

        counter = Counter(all_issues)
        patterns = []
        for issue_type, count in counter.most_common(3):
            patterns.append({
                "pattern": issue_type,
                "occurrences": count,
                "insight": f"{issue_type} errors appear in {count} of {len(jobs)} jobs",
            })

        return patterns

    def get_retraining_report(self) -> dict:
        jobs = get_all_jobs()
        total_jobs = len(jobs)

        all_issues = []
        for job in jobs:
            report = job.get("trust_report", {})
            if report:
                all_issues.extend(report.get("geometry_issues", []))

        issue_types = Counter(i.get("type", "unknown") for i in all_issues)

        return {
            "total_jobs_analyzed": total_jobs,
            "total_issues_captured": len(all_issues),
            "failure_distribution": dict(issue_types.most_common()),
            "top_retraining_priority": issue_types.most_common(1)[0][0] if issue_types else "none",
            "recommendation": self._get_recommendation(issue_types),
        }

    def _get_recommendation(self, issue_types: Counter) -> str:
        if not issue_types:
            return "Collect more jobs before retraining recommendations"
        top = issue_types.most_common(1)[0]
        return (
            f"Priority: reduce {top[0]} errors (occurring {top[1]} times). "
            f"Collect 50+ examples of this failure type before next retraining cycle."
        )
