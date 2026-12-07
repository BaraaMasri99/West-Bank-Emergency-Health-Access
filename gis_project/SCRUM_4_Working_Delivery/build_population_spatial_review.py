"""Spatial leads for population points lacking an exact boundary ID match."""
import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path

from shapely import wkb
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
GPKG = (ROOT / 'gis_project' / 'West_Bank_Emergency_Access_Data_Package_Complete' /
        'West_Bank_Emergency_Access_Data_Package' / 'processed' / 'West_Bank_Emergency_Access_Real_Data.gpkg')


def geometry(blob):
    flags = blob[3]
    sizes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
    return wkb.loads(bytes(blob)[8 + sizes[(flags >> 1) & 7]:])


con = sqlite3.connect(f'file:{GPKG}?mode=ro', uri=True)
con.row_factory = sqlite3.Row
boundaries = [dict(r) for r in con.execute('SELECT community_boundary_id, NAMEEN, Population, geom FROM community_boundaries_2017')]
polygons = [geometry(r['geom']) for r in boundaries]
tree = STRtree(polygons)
ids = {str(r['community_boundary_id']) for r in boundaries}
rows = []
for point in con.execute('SELECT community_id, community_name_en, population_2017, geom FROM communities_population_2017'):
    if str(point['community_id']) in ids:
        continue
    geom = geometry(point['geom'])
    matches = []
    for index in tree.query(geom):
        try:
            if polygons[index].covers(geom):
                matches.append(boundaries[index])
        except Exception:
            pass  # invalid source polygon: keep as unresolved
    status = 'single_spatial_candidate' if len(matches) == 1 else ('outside_all_boundaries' if not matches else 'multiple_spatial_candidates')
    rows.append({
        'community_id': point['community_id'],
        'point_name': point['community_name_en'],
        'point_population_2017': point['population_2017'],
        'spatial_candidate_count': len(matches),
        'candidate_boundary_ids': '|'.join(str(x['community_boundary_id']) for x in matches),
        'candidate_boundary_names': '|'.join(str(x['NAMEEN']) for x in matches),
        'review_status': status,
        'join_applied': 'no',
    })

assert len(rows) == 319
with (BASE / 'population_unmatched_spatial_review.csv').open('w', encoding='utf-8-sig', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
summary = {'unmatched_exact_id_points': len(rows), 'spatial_review_status': dict(Counter(x['review_status'] for x in rows)),
           'note': 'Polygon containment is a review lead only; no population ID or population value was changed.'}
target_counts = Counter(x['candidate_boundary_ids'] for x in rows if x['spatial_candidate_count'] == 1)
summary['distinct_target_boundaries'] = len(target_counts)
summary['target_boundaries_with_multiple_points'] = sum(n > 1 for n in target_counts.values())
summary['largest_point_count_in_one_boundary'] = max(target_counts.values(), default=0)
summary['population_join_rule'] = 'Do not interpret containment as a stable ID crosswalk or add point population to boundary population.'
(BASE / 'population_spatial_review_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
print(json.dumps(summary, indent=2))
