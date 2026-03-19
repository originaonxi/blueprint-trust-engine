"""
Agent 2: Geometry Validator Agent
Detects topology errors using Shapely + GEOS.
"""

from __future__ import annotations
import time
import uuid
from typing import List

try:
    from shapely.geometry import Polygon, MultiPolygon, LineString
    from shapely.ops import unary_union
    from shapely.validation import explain_validity
    import shapely
    HAS_SHAPELY = True
except ImportError:
    HAS_SHAPELY = False

from models.schemas import AgentResult, GeometryIssue, IssueType, IssueSeverity


MIN_POLYGON_AREA = 10.0
MAX_OVERLAP_RATIO = 0.05
MAX_GAP_DISTANCE = 5.0
SLIVER_ASPECT_RATIO = 20.0


class GeometryAgent:

    def validate(self, ingestion_result: dict) -> AgentResult:
        start = time.time()
        issues = []
        polygons = ingestion_result.get("polygons", [])

        if not polygons:
            return AgentResult(
                agent_name="GeometryValidator",
                success=True,
                issues=[],
                metadata={"polygon_count": 0, "message": "No polygons to validate"},
                processing_time_ms=0,
            )

        if not HAS_SHAPELY:
            return self._validate_basic(polygons, start)

        shapely_polys = []
        for poly_data in polygons:
            pts = poly_data.get("points", [])
            if len(pts) < 3:
                issues.append(GeometryIssue(
                    issue_id=str(uuid.uuid4())[:8],
                    type=IssueType.TOPOLOGY,
                    severity=IssueSeverity.CRITICAL,
                    description=f"Polygon '{poly_data.get('id', '?')}' has fewer than 3 points - invalid",
                    polygon_ids=[poly_data.get("id", "")],
                    auto_fix_available=False,
                    fix_suggestion="Add missing vertices or remove this polygon",
                ))
                shapely_polys.append(None)
                continue

            try:
                coords = [(p[0], p[1]) for p in pts]
                poly = Polygon(coords)

                if not poly.is_valid:
                    reason = explain_validity(poly)
                    issues.append(GeometryIssue(
                        issue_id=str(uuid.uuid4())[:8],
                        type=IssueType.TOPOLOGY,
                        severity=IssueSeverity.CRITICAL,
                        description=f"Polygon '{poly_data.get('id', '?')}' is self-intersecting: {reason}",
                        polygon_ids=[poly_data.get("id", "")],
                        auto_fix_available=True,
                        fix_suggestion="Apply buffer(0) to auto-fix self-intersections",
                    ))
                    poly = poly.buffer(0)

                if poly.area < MIN_POLYGON_AREA:
                    issues.append(GeometryIssue(
                        issue_id=str(uuid.uuid4())[:8],
                        type=IssueType.TOPOLOGY,
                        severity=IssueSeverity.WARNING,
                        description=f"Polygon '{poly_data.get('id', '?')}' area is {poly.area:.1f}px2 - likely a digitizing artifact",
                        polygon_ids=[poly_data.get("id", "")],
                        auto_fix_available=True,
                        fix_suggestion="Remove this sliver polygon (area below threshold)",
                    ))

                if poly.area > 0:
                    bbox = poly.bounds
                    width = bbox[2] - bbox[0]
                    height = bbox[3] - bbox[1]
                    if width > 0 and height > 0:
                        aspect = max(width, height) / min(width, height)
                        if aspect > SLIVER_ASPECT_RATIO:
                            issues.append(GeometryIssue(
                                issue_id=str(uuid.uuid4())[:8],
                                type=IssueType.GEOMETRY,
                                severity=IssueSeverity.WARNING,
                                description=f"Polygon '{poly_data.get('id', '?')}' is a sliver (aspect ratio {aspect:.0f}:1) - likely a tracing error",
                                polygon_ids=[poly_data.get("id", "")],
                                auto_fix_available=False,
                                fix_suggestion="Review and redraw this polygon - it may be a partial trace",
                            ))

                shapely_polys.append(poly)

            except Exception as e:
                issues.append(GeometryIssue(
                    issue_id=str(uuid.uuid4())[:8],
                    type=IssueType.GEOMETRY,
                    severity=IssueSeverity.CRITICAL,
                    description=f"Failed to parse polygon '{poly_data.get('id', '?')}': {e}",
                    polygon_ids=[poly_data.get("id", "")],
                    fix_suggestion="Check polygon coordinates for malformed data",
                ))
                shapely_polys.append(None)

        valid_polys = [(polygons[i], shapely_polys[i])
                       for i in range(len(polygons))
                       if shapely_polys[i] is not None and shapely_polys[i].is_valid]

        for i in range(len(valid_polys)):
            for j in range(i + 1, len(valid_polys)):
                pd_a, poly_a = valid_polys[i]
                pd_b, poly_b = valid_polys[j]

                if poly_a.intersects(poly_b):
                    intersection = poly_a.intersection(poly_b)
                    overlap_ratio = intersection.area / min(poly_a.area, poly_b.area)

                    if overlap_ratio > MAX_OVERLAP_RATIO:
                        issues.append(GeometryIssue(
                            issue_id=str(uuid.uuid4())[:8],
                            type=IssueType.TOPOLOGY,
                            severity=IssueSeverity.WARNING if overlap_ratio < 0.2 else IssueSeverity.CRITICAL,
                            description=f"Polygons '{pd_a.get('id', '?')}' and '{pd_b.get('id', '?')}' overlap by {overlap_ratio * 100:.1f}%",
                            polygon_ids=[pd_a.get("id", ""), pd_b.get("id", "")],
                            location={
                                "x": intersection.centroid.x,
                                "y": intersection.centroid.y,
                            },
                            auto_fix_available=True,
                            fix_suggestion=f"Clip '{pd_b.get('id', '?')}' boundary to remove overlap with '{pd_a.get('id', '?')}'",
                        ))

        issues.extend(self._check_gaps(valid_polys))

        ms = int((time.time() - start) * 1000)
        return AgentResult(
            agent_name="GeometryValidator",
            success=True,
            issues=issues,
            metadata={
                "polygon_count": len(polygons),
                "valid_polygons": len(valid_polys),
                "issues_found": len(issues),
            },
            processing_time_ms=ms,
        )

    def _check_gaps(self, valid_polys: list) -> list:
        issues = []
        for i in range(len(valid_polys)):
            for j in range(i + 1, len(valid_polys)):
                pd_a, poly_a = valid_polys[i]
                pd_b, poly_b = valid_polys[j]

                dist = poly_a.distance(poly_b)
                if 0 < dist < MAX_GAP_DISTANCE:
                    issues.append(GeometryIssue(
                        issue_id=str(uuid.uuid4())[:8],
                        type=IssueType.TOPOLOGY,
                        severity=IssueSeverity.WARNING,
                        description=f"Gap of {dist:.1f}px between '{pd_a.get('id', '?')}' and '{pd_b.get('id', '?')}' - missing coverage area",
                        polygon_ids=[pd_a.get("id", ""), pd_b.get("id", "")],
                        auto_fix_available=True,
                        fix_suggestion="Snap boundary to close gap - may affect area calculation",
                    ))
        return issues

    def _validate_basic(self, polygons: list, start: float) -> AgentResult:
        issues = []
        for poly in polygons:
            pts = poly.get("points", [])
            if len(pts) < 3:
                issues.append(GeometryIssue(
                    issue_id=str(uuid.uuid4())[:8],
                    type=IssueType.TOPOLOGY,
                    severity=IssueSeverity.CRITICAL,
                    description=f"Polygon '{poly.get('id', '?')}' has fewer than 3 points",
                    polygon_ids=[poly.get("id", "")],
                    fix_suggestion="Add missing vertices",
                ))
        ms = int((time.time() - start) * 1000)
        return AgentResult(
            agent_name="GeometryValidator",
            success=True,
            issues=issues,
            metadata={"shapely": False},
            processing_time_ms=ms,
        )
