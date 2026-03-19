"""
Agent 1: Ingestion & Preprocessing Agent
Handles PDF/SVG/image input.
Extracts polygons, text, and metadata.
Normalizes coordinate systems.
"""

from __future__ import annotations
import io
import json
import time
import base64
import uuid
from pathlib import Path
from typing import Optional
import re

try:
    import fitz  # PyMuPDF
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False

try:
    import cv2
    import numpy as np
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

from models.schemas import AgentResult, GeometryIssue, IssueType, IssueSeverity


class IngestionAgent:

    def process(self, file_path: str) -> dict:
        """
        Process input file and extract structured data.
        """
        start = time.time()
        path = Path(file_path)
        ext = path.suffix.lower()

        result = {
            "polygons": [],
            "page_width": 800,
            "page_height": 600,
            "text_blocks": [],
            "scale_candidates": [],
            "image_base64": None,
            "metadata": {"filename": path.name, "format": ext},
        }

        if ext == ".pdf" and HAS_PYMUPDF:
            result = self._process_pdf(file_path, result)
        elif ext in (".png", ".jpg", ".jpeg", ".tiff", ".tif"):
            result = self._process_image(file_path, result)
        elif ext == ".svg":
            result = self._process_svg(file_path, result)
        elif ext == ".json":
            result = self._process_json(file_path, result)
        else:
            result = self._process_json(file_path, result)

        result["scale_candidates"] = self._extract_scale_candidates(
            result.get("text_blocks", [])
        )

        ms = int((time.time() - start) * 1000)
        result["processing_time_ms"] = ms

        return result

    def _process_pdf(self, file_path: str, result: dict) -> dict:
        doc = fitz.open(file_path)
        page = doc[0]

        result["page_width"] = page.rect.width
        result["page_height"] = page.rect.height

        text_dict = page.get_text("dict")
        for block in text_dict.get("blocks", []):
            if block.get("type") == 0:
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text = span.get("text", "").strip()
                        if text:
                            bbox = span.get("bbox", [0, 0, 0, 0])
                            result["text_blocks"].append({
                                "text": text,
                                "x": bbox[0],
                                "y": bbox[1],
                                "width": bbox[2] - bbox[0],
                                "height": bbox[3] - bbox[1],
                            })

        mat = fitz.Matrix(1.5, 1.5)
        pix = page.get_pixmap(matrix=mat)
        img_bytes = pix.tobytes("png")
        result["image_base64"] = base64.b64encode(img_bytes).decode()

        doc.close()
        return result

    def _process_image(self, file_path: str, result: dict) -> dict:
        with open(file_path, "rb") as f:
            img_bytes = f.read()
        result["image_base64"] = base64.b64encode(img_bytes).decode()

        if HAS_CV2:
            img = cv2.imread(file_path)
            if img is not None:
                h, w = img.shape[:2]
                result["page_width"] = float(w)
                result["page_height"] = float(h)
        return result

    def _process_svg(self, file_path: str, result: dict) -> dict:
        with open(file_path, "r") as f:
            content = f.read()
        poly_matches = re.findall(r'points="([^"]+)"', content)
        for i, pts in enumerate(poly_matches):
            coords = [float(x) for x in pts.replace(",", " ").split()]
            points = [[coords[j], coords[j + 1]] for j in range(0, len(coords) - 1, 2)]
            result["polygons"].append({
                "id": f"poly_{i}",
                "points": points,
                "label": "unknown",
                "area": 0,
            })
        return result

    def _process_json(self, file_path: str, result: dict) -> dict:
        """Process mock takeoff JSON data."""
        try:
            with open(file_path, "r") as f:
                data = json.load(f)
            result["polygons"] = data.get("polygons", [])
            result["page_width"] = data.get("page_width", 800)
            result["page_height"] = data.get("page_height", 600)
            result["text_blocks"] = data.get("text_blocks", [])
            result["metadata"].update(data.get("metadata", {}))
        except Exception as e:
            result["metadata"]["parse_error"] = str(e)
        return result

    def _extract_scale_candidates(self, text_blocks: list) -> list:
        """Extract potential scale notations from text."""
        scale_patterns = [
            r'1["\']?\s*[=:]\s*\d+',
            r'1\s*:\s*\d+',
            r'scale\s*[=:]\s*[\d"\'\.]+',
            r'\d+\s*["\']?\s*=\s*\d+\s*["\']?',
        ]
        candidates = []
        for block in text_blocks:
            text = block.get("text", "")
            for pattern in scale_patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    candidates.append({
                        "text": text,
                        "x": block.get("x", 0),
                        "y": block.get("y", 0),
                    })
        return candidates
