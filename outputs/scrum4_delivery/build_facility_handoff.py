"""Project SCRUM-3 facility catalogue onto the provisional SCRUM-4 graph.

This is a reproducible snap audit, not a claim of emergency availability.
"""
import csv
import json
from collections import Counter
from pathlib import Path

from pyproj import Transformer
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
TEAM = ROOT / 'West-Bank-Emergency-Health-Access-Team-Baseline' / 'West-Bank-Emergency-Health-Access'
FACILITIES = TEAM / 'data' / 'catalogues' / 'facilities.csv'
MAX_SNAP_M = 500.0

with (BASE / 'road_graph_nodes.csv').open(encoding='utf-8-sig', newline='') as f:
    nodes = list(csv.DictReader(f))
with FACILITIES.open(encoding='utf-8-sig', newline='') as f:
    facilities = list(csv.DictReader(f))

xy = [(float(n['easting_m']), float(n['northing_m'])) for n in nodes]
tree = cKDTree(xy)
transform = Transformer.from_crs('EPSG:4326', 'EPSG:32636', always_xy=True)
rows = []
for facility in facilities:
    x, y = transform.transform(float(facility['longitude']), float(facility['latitude']))
    distance, index = tree.query((x, y))
    indicated = facility['emergency_capability_indicated'].lower() == 'true'
    status = 'candidate_needs_review' if indicated and distance <= MAX_SNAP_M else (
        'snap_too_far' if distance > MAX_SNAP_M else 'capability_not_indicated')
    rows.append({
        'facility_id': facility['facility_id'],
        'facility_name': facility['facility_name'],
        'facility_class': facility['facility_class'],
        'emergency_capability_indicated': facility['emergency_capability_indicated'],
        'emergency_capability_verification': facility['emergency_capability_verification'],
        'verification_status': facility['verification_status'],
        'longitude': facility['longitude'], 'latitude': facility['latitude'],
        'candidate_node_id': nodes[index]['node_id'],
        'candidate_snap_distance_m': round(float(distance), 2),
        'max_snap_m': MAX_SNAP_M,
        'review_status': status,
        'operational_availability': 'unknown',
    })

assert len(rows) == 802 and len({r['facility_id'] for r in rows}) == 802
assert all(float(r['candidate_snap_distance_m']) >= 0 for r in rows)
with (BASE / 'facility_network_snap_audit.csv').open('w', encoding='utf-8-sig', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

summary = {
    'facility_count': len(rows),
    'emergency_capability_indicated_count': sum(r['emergency_capability_indicated'].lower() == 'true' for r in rows),
    'max_snap_m': MAX_SNAP_M,
    'review_status_counts': dict(Counter(r['review_status'] for r in rows)),
    'crs_input': 'EPSG:4326 longitude latitude',
    'crs_network': 'EPSG:32636 metres',
    'meaning': 'nearest network node only; no verified driveway/access/operational status',
}
(BASE / 'facility_network_snap_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(summary, indent=2))
