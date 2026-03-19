"""
Generates 3 demo blueprint takeoff JSON files:
1. clean_takeoff.json - high trust, auto-approve
2. medium_takeoff.json - medium trust, quick review
3. ugly_takeoff.json - low trust, full QA
"""

import json
import os
import math

os.makedirs("demo/demo_blueprints", exist_ok=True)

def make_rect(x, y, w, h, label, poly_id):
    return {
        "id": poly_id,
        "label": label,
        "points": [[x, y], [x + w, y], [x + w, y + h], [x, y + h]],
        "area": w * h,
    }

def make_polygon(points, label, poly_id, area=None):
    if area is None:
        n = len(points)
        area = abs(sum(
            points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1]
            for i in range(n)
        )) / 2
    return {"id": poly_id, "label": label, "points": points, "area": area}

# --- CLEAN TAKEOFF (score ~92, auto-approve) ---
clean = {
    "page_width": 800,
    "page_height": 600,
    "metadata": {
        "project": "Oakwood Commercial Park",
        "sheet": "L-01",
        "description": "Clean high-quality landscaping takeoff",
    },
    "text_blocks": [
        {"text": "Scale: 1\" = 20'", "x": 10, "y": 10},
        {"text": "Project: Oakwood Commercial Park", "x": 10, "y": 25},
        {"text": "Sheet L-01 Landscaping Plan", "x": 10, "y": 40},
    ],
    "polygons": [
        make_rect(50, 50, 200, 150, "lawn", "lawn_01"),
        make_rect(260, 50, 180, 150, "lawn", "lawn_02"),
        make_rect(50, 210, 390, 80, "parking_lot", "parking_01"),
        make_rect(50, 300, 120, 100, "planting_bed", "bed_01"),
        make_rect(180, 300, 120, 100, "planting_bed", "bed_02"),
        make_rect(310, 300, 130, 100, "planting_bed", "bed_03"),
        make_rect(50, 410, 390, 40, "sidewalk", "walk_01"),
        make_rect(150, 460, 190, 80, "driveway", "drive_01"),
    ],
}

# --- MEDIUM TAKEOFF (score ~68, quick review) ---
medium_polygons = [
    # Two asphalt regions that overlap by ~16%
    make_rect(50, 50, 200, 150, "asphalt", "asph_01"),
    make_rect(220, 50, 180, 150, "asphalt", "asph_02"),
    make_rect(50, 210, 390, 80, "parking_lot", "parking_01"),
    # Self-intersecting polygon (bowtie shape)
    make_polygon([[50, 300], [170, 400], [50, 400], [170, 300]], "hardscape", "hard_01", area=6000),
    # Sliver polygon (digitizing error)
    make_polygon([[170, 300], [172, 300], [172, 400], [170, 400]], "concrete", "sliver_01", area=200),
    make_rect(180, 300, 120, 100, "hardscape", "hard_02"),
    # Irrigation zone WITHOUT planting beds triggers semantic warning
    make_rect(310, 300, 130, 100, "irrigation_zone", "irrig_01"),
    make_rect(50, 410, 390, 40, "sidewalk", "walk_01"),
    # Gap between sidewalk and driveway (5px)
    make_rect(150, 455, 190, 80, "driveway", "drive_01"),
]

medium = {
    "page_width": 800,
    "page_height": 600,
    "metadata": {
        "project": "Riverside Office Complex",
        "sheet": "L-02",
        "description": "Medium quality takeoff with some issues",
    },
    "text_blocks": [
        {"text": "Scale: 1\" = 20'", "x": 10, "y": 10},
        {"text": "Note: irrigation per spec sheet 3", "x": 10, "y": 25},
    ],
    "polygons": medium_polygons,
}

# --- UGLY TAKEOFF (score ~35, full QA) ---
ugly_polygons = [
    make_polygon(
        [[50, 50], [250, 200], [50, 200], [250, 50]],
        "lawn",
        "lawn_bad_01",
        area=20000,
    ),
    make_rect(300, 50, 200, 200, "parking_stall", "park_01"),
    make_polygon([[50, 210], [52, 210], [52, 400], [50, 400]], "concrete", "sliver_01", area=380),
    make_rect(100, 420, 300, 20, "curb", "curb_01"),
    make_rect(50, 300, 200, 100, "planting_bed", "bed_01"),
    make_rect(130, 300, 200, 100, "planting_bed", "bed_02"),
    make_rect(50, 460, 390, 60, "driveway", "drive_01"),
    make_rect(50, 300, 200, 100, "lawn", "dup_01"),
]

ugly = {
    "page_width": 800,
    "page_height": 600,
    "metadata": {
        "project": "Unknown Project",
        "sheet": "scan_001",
        "description": "Low quality scanned plan with multiple issues",
    },
    "text_blocks": [
        {"text": "revised 3/15", "x": 10, "y": 10},
    ],
    "polygons": ugly_polygons,
}

for name, data in [("clean_takeoff", clean), ("medium_takeoff", medium), ("ugly_takeoff", ugly)]:
    path = f"demo/demo_blueprints/{name}.json"
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    print(f"Created {path}")

print("\nDemo data ready.")
