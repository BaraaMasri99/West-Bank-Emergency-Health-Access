"""Reproducible, read-only audit of the existing SCRUM-4 GIS outputs.

Uses the completed single-part roads and GRASS component labels. It does not
edit geometries or infer legal road access/directions from a basemap.
"""
import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
import networkx as nx

from shapely import wkb
from shapely.geometry import Point
from shapely.strtree import STRtree

try:
    from .direction_rules import VirtualDirectionRules
except ImportError:
    from direction_rules import VirtualDirectionRules

_parser = argparse.ArgumentParser(description=__doc__)
_parser.add_argument("--project-root", type=Path)
_parser.add_argument("--output-dir", type=Path, help="Optional separate audit-output directory")
_args = _parser.parse_args()

APP = _args.project_root or Path(__file__).resolve().parents[3]
ROOT = APP / 'data' / 'processed' / 'road_network'
OUT = _args.output_dir or ROOT / 'review'


def table(path):
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    name = con.execute("SELECT table_name FROM gpkg_contents WHERE data_type='features' LIMIT 1").fetchone()[0]
    con.row_factory = sqlite3.Row
    return con, name


def shape(blob):
    if blob is None:
        return None
    flags = blob[3]
    envelope = (flags >> 1) & 7
    sizes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
    return wkb.loads(bytes(blob)[8 + sizes[envelope]:])


roads_db, roads_table = table(ROOT / "West_Bank_Roads_Singleparts.gpkg")
comp_db, comp_table = table(ROOT / "West_Bank_Road_Components_Lines.gpkg")
roads = []
for row in roads_db.execute(f'SELECT * FROM "{roads_table}"'):
    geom = shape(row['geom'])
    if geom is None or geom.is_empty:
        continue
    roads.append(dict(row) | {'_geom': geom})

components = []
for row in comp_db.execute(f'SELECT * FROM "{comp_table}"'):
    geom = shape(row['geom'])
    if geom is None or geom.is_empty:
        continue
    components.append(dict(row) | {'_geom': geom})

# Geometry matching is checked explicitly. GRASS `cat` and output `fid` are
# regenerated identifiers, not an assumed stable link back to source roads.
def key(g):
    coordinates = tuple((round(x, 5), round(y, 5)) for x, y in g.coords)
    return min(coordinates, coordinates[::-1])


road_by_geom = defaultdict(list)
road_by_fid = {}
for i, r in enumerate(roads):
    road_by_geom[key(r['_geom'])].append(i)
    road_by_fid[int(r['fid'])] = r

matched = defaultdict(list)
unmatched = []
for c in components:
    candidates = road_by_geom.get(key(c['_geom']), [])
    source = road_by_fid.get(int(c['cat']))
    if source is not None and key(source['_geom']) == key(c['_geom']):
        matched[int(c['comp'])].append(source)
    else:
        unmatched.append({'comp': c['comp'], 'cat': c['cat'], 'matching_roads': len(candidates), 'candidate_fids': [roads[i]['fid'] for i in candidates]})

main = matched[1]
main_ends = [Point(r['_geom'].coords[0]) for r in main] + [Point(r['_geom'].coords[-1]) for r in main]
tree = STRtree(main_ends)
rows = []
for comp_id, members in sorted(matched.items()):
    if comp_id == 1:
        continue
    nearest = None
    nearest_xy = None
    for r in members:
        for xy in (r['_geom'].coords[0], r['_geom'].coords[-1]):
            point = Point(xy)
            idx = tree.nearest(point)
            dist = float(point.distance(main_ends[idx]))
            if nearest is None or dist < nearest:
                nearest = dist
                nearest_xy = xy
    classes = Counter(str(r['road_class']) for r in members)
    unsuitable = sum(1 for r in members if r['road_class'] in ('Military fence', 'Main Proposed', '356'))
    unknown = sum(1 for r in members if r['road_class'] == 'Unknown')
    road_ids = sorted({str(r['road_id']) for r in members})
    rows.append({
        'component_id': comp_id, 'segment_count': len(members),
        'road_ids': '|'.join(road_ids),
        'classes': json.dumps(classes, ensure_ascii=False, sort_keys=True),
        'unsuitable_class_count': unsuitable, 'unknown_class_count': unknown,
        'nearest_endpoint_gap_m': round(nearest, 2),
        'nearest_endpoint_easting': round(nearest_xy[0], 2),
        'nearest_endpoint_northing': round(nearest_xy[1], 2),
        'review_priority': 'high' if nearest <= 100 and unsuitable == 0 else 'normal',
        'review_status': 'unverified',
        'routing_action': 'retain_disconnected_until_verified',
    })

OUT.mkdir(parents=True, exist_ok=True)
with (OUT / 'disconnected_components.csv').open('w', newline='', encoding='utf-8-sig') as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

review = {
    'source_road_segments': len(roads), 'component_lines': len(components),
    'components': len(matched), 'main_component_segments': len(main),
    'disconnected_components': len(rows),
    'disconnected_segments': sum(r['segment_count'] for r in rows),
    'ambiguous_or_unmatched_component_lines': len(unmatched),
    'high_priority_components': sum(r['review_priority'] == 'high' for r in rows),
    'gap_definition': 'minimum endpoint-to-main-component-endpoint Euclidean distance in EPSG:32636 metres; not a legal or physical road connection',
}
(OUT / 'audit_summary.json').write_text(json.dumps(review, indent=2, ensure_ascii=False), encoding='utf-8')
if unmatched:
    (OUT / 'unmatched_component_geometries.json').write_text(json.dumps(unmatched, indent=2), encoding='utf-8')

def write_csv(name, records, columns):
    with (OUT / name).open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(records)


excluded_classes = {'Military fence?', 'Main Proposed ?', '356'}
speed_review = []
for r in roads:
    if r['assumed_speed_kmh'] is None:
        cls = str(r['road_class'])
        speed_review.append({
            'segment_fid': r['fid'], 'road_id': r['road_id'], 'road_class': cls,
            'length_m': r['length_m'],
            'provisional_routing_decision': 'exclude' if cls in excluded_classes else 'manual_review',
            'reason': 'No supported speed assumption; class needs source verification',
            'speed_kmh': '', 'travel_time_min': '',
        })
write_csv('roads_missing_speed.csv', speed_review, list(speed_review[0]))
review['roads_missing_speed'] = len(speed_review)
review['missing_speed_by_class'] = dict(Counter(x['road_class'] for x in speed_review))

data_gpkg = APP / 'data' / 'processed' / 'West_Bank_Emergency_Access_Real_Data.gpkg'
data = sqlite3.connect(f'file:{data_gpkg}?mode=ro', uri=True)
data.row_factory = sqlite3.Row
points = [dict(r) for r in data.execute('SELECT community_id, community_name_en, population_2017 FROM communities_population_2017')]
boundaries = [dict(r) for r in data.execute('SELECT community_boundary_id, NAMEEN, Population FROM community_boundaries_2017')]
by_id = defaultdict(list)
for b in boundaries:
    by_id[str(b['community_boundary_id'])].append(b)
population_audit = []
for p in points:
    candidates = by_id.get(str(p['community_id']), [])
    status = 'unique_id_match' if len(candidates) == 1 else ('unmatched' if len(candidates) == 0 else 'duplicate_boundary_id')
    b = candidates[0] if len(candidates) == 1 else {}
    population_audit.append({
        'community_id': p['community_id'], 'point_name': p['community_name_en'],
        'point_population_2017': p['population_2017'], 'boundary_count': len(candidates),
        'boundary_name': b.get('NAMEEN', ''), 'boundary_population_source': b.get('Population', ''),
        'join_status': status,
        'population_conflict': bool(b and str(p['population_2017']) != str(b.get('Population'))),
    })
write_csv('community_boundary_join_audit.csv', population_audit, list(population_audit[0]))
review['community_points'] = len(points)
review['community_boundaries'] = len(boundaries)
review['population_join_status'] = dict(Counter(x['join_status'] for x in population_audit))
review['population_conflicts_on_unique_match'] = sum(x['population_conflict'] for x in population_audit)

obstacles = [dict(r) for r in data.execute('SELECT obstacle_id, source_dataset, is_live, closure_type, ClosureTyp, closurestatus, closure_status, gatestatus, status_explain_tc, monthyear, creationdate, created_date, last_edited_date, collection_linear FROM dated_access_obstacles')]
obstacle_audit = []
for o in obstacles:
    obstacle_audit.append({
        'obstacle_id': o['obstacle_id'], 'source_dataset': o['source_dataset'],
        'is_live': o['is_live'],
        'type_raw': next((str(o[x]) for x in ('closure_type','ClosureTyp') if o[x] not in (None,'')), ''),
        'status_raw': next((str(o[x]) for x in ('status_explain_tc','closure_status','closurestatus','gatestatus') if o[x] not in (None,'')), ''),
        'date_raw': next((str(o[x]) for x in ('monthyear','creationdate','created_date','last_edited_date','collection_linear') if o[x] not in (None,'')), ''),
        'routing_impact_verified': 'no',
    })
write_csv('obstacle_provenance_audit.csv', obstacle_audit, list(obstacle_audit[0]))
review['obstacles'] = len(obstacles)
review['obstacles_by_source'] = dict(Counter(x['source_dataset'] for x in obstacle_audit))

# Keep the endpoint topology and attach separately labelled virtual directions.
direction_rules = VirtualDirectionRules(APP)
# It is an inspectable baseline rather than a certified emergency routing graph.
nodes = {}
graph = nx.Graph()
edges = []
for r in roads:
    if r['assumed_speed_kmh'] is None or not r['travel_time_min'] or r['travel_time_min'] <= 0:
        continue
    endpoints = []
    for xy in (r['_geom'].coords[0], r['_geom'].coords[-1]):
        k = (round(xy[0], 2), round(xy[1], 2))
        if k not in nodes:
            nodes[k] = len(nodes) + 1
        endpoints.append(nodes[k])
    edge = {
        'segment_fid': r['fid'], 'road_id': r['road_id'],
        'from_node': endpoints[0], 'to_node': endpoints[1],
        'length_m': r['length_m'], 'assumed_speed_kmh': r['assumed_speed_kmh'],
        'travel_time_min': r['travel_time_min'],
        'direction_assumption': 'both_unverified',
    }
    edge.update(direction_rules.fields(r['road_id'], r['_geom'].coords[0], r['_geom'].coords[-1], r['travel_time_min']))
    edges.append(edge)
    graph.add_edge(*endpoints, weight=float(r['travel_time_min']))
write_csv('road_graph_edges.csv', edges, list(edges[0]))
write_csv('road_graph_nodes.csv',
          [{'node_id': v, 'easting_m': k[0], 'northing_m': k[1]} for k, v in nodes.items()],
          ['node_id','easting_m','northing_m'])
review['baseline_graph'] = {
    'crs': 'EPSG:32636', 'node_count': len(nodes), 'edge_segments': len(edges),
    'connected_components': nx.number_connected_components(graph),
    'excluded_no_speed_segments': len(roads) - len(edges),
    'direction_assumption': 'both_unverified',
    'junction_rule': 'exact endpoints rounded to 0.01 m only',
    'virtual_direction_counts': dict(Counter(e['direction_sim'] for e in edges)),
    'virtual_cost_unit': 'seconds',
    'virtual_directions_verified': False,
}
(OUT / 'audit_summary.json').write_text(json.dumps(review, indent=2, ensure_ascii=False), encoding='utf-8')
print(json.dumps(review, indent=2))
