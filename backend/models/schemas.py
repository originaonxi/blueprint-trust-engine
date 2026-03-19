from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from enum import Enum

class QARoute(str, Enum):
    AUTO_APPROVE = "auto_approve"
    QUICK_REVIEW = "quick_review"
    FULL_QA = "full_qa"

class IssueSeverity(str, Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"

class IssueType(str, Enum):
    GEOMETRY = "geometry"
    SCALE = "scale"
    SEMANTIC = "semantic"
    TOPOLOGY = "topology"

class GeometryIssue(BaseModel):
    issue_id: str
    type: IssueType
    severity: IssueSeverity
    description: str
    polygon_ids: List[str] = []
    location: Optional[Dict[str, float]] = None
    auto_fix_available: bool = False
    fix_suggestion: str = ""

class ScaleAnalysis(BaseModel):
    detected_scale: Optional[str] = None
    scale_text_found: bool = False
    scale_confidence: float = 0.0
    anomalies: List[str] = []
    impossible_values: List[str] = []

class SemanticAnalysis(BaseModel):
    label_conflicts: List[str] = []
    coverage_gaps: List[str] = []
    scope_mismatches: List[str] = []
    claude_summary: str = ""

class AgentResult(BaseModel):
    agent_name: str
    success: bool
    issues: List[GeometryIssue] = []
    metadata: Dict[str, Any] = {}
    processing_time_ms: int = 0

class TrustReport(BaseModel):
    job_id: str
    filename: str
    trust_score: int  # 0-100
    qa_route: QARoute
    total_issues: int
    critical_issues: int
    warning_issues: int
    geometry_issues: List[GeometryIssue] = []
    scale_analysis: Optional[ScaleAnalysis] = None
    semantic_analysis: Optional[SemanticAnalysis] = None
    agent_results: List[AgentResult] = []
    estimated_review_minutes: float = 0
    estimated_savings_minutes: float = 0
    plain_english_summary: str = ""
    hotspots: List[Dict] = []  # top 3 areas needing attention

class JobStatus(BaseModel):
    job_id: str
    status: str  # pending, processing, complete, error
    progress: int = 0
    trust_report: Optional[TrustReport] = None

class CorrectionInput(BaseModel):
    job_id: str
    polygon_id: str
    correction_type: str
    original_value: str
    corrected_value: str
    notes: str = ""

class DashboardStats(BaseModel):
    total_jobs: int
    auto_approved: int
    quick_review: int
    full_qa: int
    avg_trust_score: float
    total_minutes_saved: float
    top_failure_modes: List[Dict[str, Any]]
    auto_approval_rate: float
