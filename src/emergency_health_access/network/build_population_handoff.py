"""Build the SCRUM-4 population handoff without changing shared source data.

Requires shapely >= 2 and pyproj. Default paths resolve from this file when it
is installed under src/emergency_health_access/network in the team project.
Geographic containment is an operational area relation, not an ID equivalence.
"""
import argparse
import csv
import hashlib
import json
import math
import re
import sqlite3
import struct
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely import make_valid, wkb
from shapely.geometry import MultiPolygon, Point
from shapely.strtree import STRtree


def load_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def write_csv(path, records):
    if not records:
        raise ValueError('Refusing to write a headerless empty table')
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def numeric(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(str(value).strip())
    except (ValueError, TypeError):
        return None
    if not math.isfinite(result) or result < 0 or not result.is_integer():
        return None
    return int(result)


def normalized_name(value):
    value = unicodedata.normalize('NFKD', value or '').casefold()
    value = ''.join(ch for ch in value if not unicodedata.combining(ch))
    value = value.translate(str.maketrans({'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ى': 'ي'}))
    return re.sub(r'[^\w]+', '', value)


def decode_geometry(blob):
    if blob[:2] != b'GP':
        raise ValueError('Expected a GeoPackage geometry')
    offset = 8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(blob[3] >> 1) & 7]
    return wkb.loads(bytes(blob)[offset:])


def encode_geometry(geom):
    # Little-endian standard GeoPackage header, empty envelope, EPSG:4326.
    return b'GP\x00\x01' + struct.pack('<i', 4326) + wkb.dumps(geom, byte_order=1)


def polygonal(geom):
    if geom.geom_type == 'Polygon':
        return MultiPolygon([geom])
    if geom.geom_type == 'MultiPolygon':
        return geom
    parts = []
    for part in getattr(geom, 'geoms', []):
        if part.geom_type in {'Polygon', 'MultiPolygon', 'GeometryCollection'}:
            parts.extend(list(polygonal(part).geoms))
    if not parts:
        raise ValueError('Source boundary has no polygonal area')
    return MultiPolygon(parts)


def write_geopackage(path, source_connection, layers):
    connection = sqlite3.connect(path)
    connection.execute('PRAGMA application_id=1196444487')
    connection.execute('PRAGMA user_version=10300')
    for table in ['gpkg_spatial_ref_sys', 'gpkg_contents', 'gpkg_geometry_columns']:
        ddl = source_connection.execute('SELECT sql FROM sqlite_master WHERE name=?', (table,)).fetchone()[0]
        connection.execute(ddl)
    srs_rows = source_connection.execute('SELECT * FROM gpkg_spatial_ref_sys').fetchall()
    connection.executemany('INSERT INTO gpkg_spatial_ref_sys VALUES (' + ','.join('?' for _ in srs_rows[0]) + ')', [tuple(row) for row in srs_rows])
    for table, records, geometries, geometry_type in layers:
        fields = list(records[0])
        types = {}
        for field in fields:
            values = [r[field] for r in records if r[field] is not None]
            types[field] = ('INTEGER' if all(isinstance(v, int) for v in values) else 'REAL' if all(isinstance(v, (int, float)) for v in values) else 'TEXT') if values else 'TEXT'
        columns = ','.join('"' + field + '" ' + types[field] for field in fields)
        connection.execute(f'CREATE TABLE "{table}" (fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, geom {geometry_type}, {columns})')
        field_sql = ','.join('"' + field + '"' for field in fields)
        sql = f'INSERT INTO "{table}" (geom,{field_sql}) VALUES (' + ','.join('?' for _ in range(len(fields) + 1)) + ')'
        connection.executemany(sql, [(encode_geometry(g), *[r[f] for f in fields]) for r, g in zip(records, geometries)])
        bounds = (min(g.bounds[0] for g in geometries), min(g.bounds[1] for g in geometries), max(g.bounds[2] for g in geometries), max(g.bounds[3] for g in geometries))
        connection.execute('INSERT INTO gpkg_contents (table_name,data_type,identifier,description,min_x,min_y,max_x,max_y,srs_id) VALUES (?,?,?,?,?,?,?,?,?)', (table, 'features', table, 'Derived SCRUM-4 handoff; see population_policy.md', *bounds, 4326))
        connection.execute('INSERT INTO gpkg_geometry_columns VALUES (?,?,?,?,?,?)', (table, 'geom', geometry_type, 4326, 0, 0))
        connection.execute(f'CREATE UNIQUE INDEX "{table}_key" ON "{table}" ("{fields[0]}")')
    connection.commit()
    assert connection.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    connection.close()


def build(root, output):
    source_path = root / 'data/processed/West_Bank_Emergency_Access_Real_Data.gpkg'
    catalogue_path = root / 'data/catalogues/locality_centroids.csv'
    output.mkdir(parents=True, exist_ok=True)
    if (output / 'SCRUM4_Community_Population_Handoff.gpkg').exists():
        raise FileExistsError('Output exists; use a fresh output directory to preserve previous results')
    catalogue = load_csv(catalogue_path)
    assert len({p['place_id'] for p in catalogue}) == len(catalogue)
    with sqlite3.connect(source_path.as_uri() + '?mode=ro', uri=True) as source:
        source.row_factory = sqlite3.Row
        assert source.execute("SELECT srs_id FROM gpkg_geometry_columns WHERE table_name='community_boundaries_2017'").fetchone()[0] == 4326
        boundaries = [dict(r) for r in source.execute('SELECT * FROM community_boundaries_2017 ORDER BY fid')]
        source_points = [dict(r) for r in source.execute('SELECT * FROM communities_population_2017 ORDER BY fid')]
        source_point_groups = defaultdict(list)
        for p in source_points:
            source_point_groups[str(p['community_id'])].append(p)
        by_id = {str(b['community_boundary_id']): b for b in boundaries}
        assert len(by_id) == len(boundaries)
        geoms = []
        for b in boundaries:
            original = decode_geometry(b['geom'])
            b['_source_geometry_valid'] = original.is_valid
            geom = polygonal(original if original.is_valid else make_valid(original))
            assert geom.is_valid and not geom.is_empty
            b['_geometry'] = geom
            b['_key'] = 'WB_BOUNDARY_GEOMOLG_' + str(b['community_boundary_id'])
            geoms.append(geom)
        tree = STRtree(geoms)
        node_rows = load_csv(root / 'data/processed/road_network/review/road_graph_nodes.csv')
        node_geoms = [Point(float(n['easting_m']), float(n['northing_m'])) for n in node_rows]
        node_tree = STRtree(node_geoms)
        to_metric = Transformer.from_crs('EPSG:4326', 'EPSG:32636', always_xy=True)
        points, point_geometries, crosswalk, reviews = [], [], [], []
        boundary_places = defaultdict(list)
        missing_points = []
        for p in catalogue:
            point = Point(float(p['longitude']), float(p['latitude']))
            originals = [s for s in source_point_groups[p['source_place_id']] if decode_geometry(s['geom']).distance(point) < 1e-7]
            assert len(originals) == 1, ('Ambiguous catalogue/source linkage', p['place_id'])
            source_point = originals[0]
            indices = sorted(int(i) for i in tree.query(point, predicate='intersects') if geoms[int(i)].covers(point))
            b = boundaries[indices[0]] if len(indices) == 1 else None
            exact = by_id.get(p['source_place_id']) if p['source_place_id'] not in {'0', ''} else None
            exact_spatial = bool(exact and exact['_geometry'].covers(point))
            if exact:
                id_status = 'exact_source_id' if exact_spatial else 'exact_id_spatial_conflict'
            elif b and any(normalized_name(p[a]) and normalized_name(p[a]) == normalized_name(b[z]) for a, z in [('community_name_en', 'NAMEEN'), ('community_name_ar', 'NAMEAR')]):
                id_status = 'name_location_candidate_not_official_equivalence'
            else:
                id_status = 'no_exact_source_id'
            point_pop = numeric(p['population_2017'])
            exact_pop = numeric(exact['Population']) if exact else None
            comparison = ('missing_point_population' if point_pop is None else 'missing_boundary_population' if exact_pop is None else 'equal' if point_pop == exact_pop else 'different_numeric_values') if exact else 'not_same_id_comparison'
            metric = Point(*to_metric.transform(point.x, point.y))
            nearest_index = int(node_tree.nearest(metric))
            distance = metric.distance(node_geoms[nearest_index])
            base = {
                'place_id': p['place_id'], 'source_place_id': p['source_place_id'],
                'community_name_en': p['community_name_en'], 'community_name_ar': p['community_name_ar'],
                'governorate': p['governorate'], 'longitude': point.x, 'latitude': point.y,
                'point_population_2017': point_pop, 'point_population_raw': p['population_2017_source_value'],
                'point_population_source': p['population_source'],
                'point_population_status': 'available_source_value_not_area_total' if point_pop is not None else 'unavailable_or_included_elsewhere',
                'boundary_id': b['_key'] if b else None,
                'source_boundary_id': str(b['community_boundary_id']) if b else None,
                'boundary_name_en': b['NAMEEN'] if b else None,
                'geographic_join_status': 'unique_containment' if len(indices) == 1 else 'unresolved_multiple' if indices else 'unresolved_outside',
                'source_id_match_status': id_status,
                'exact_id_boundary_id': exact['_key'] if exact else None,
                'population_comparison': comparison,
                'nearest_node_id': int(node_rows[nearest_index]['node_id']),
                'snap_distance_m': round(distance, 3),
                'snap_status': 'candidate_within_500m' if distance <= 500 else 'outside_500m_review',
                'reference_year': 2017, 'crs': 'EPSG:4326', 'is_synthetic': 0,
            }
            points.append(base)
            point_geometries.append(point)
            crosswalk.append({k: base[k] for k in ['place_id','source_place_id','community_name_en','boundary_id','source_boundary_id','boundary_name_en','geographic_join_status','source_id_match_status','exact_id_boundary_id','population_comparison']})
            if b:
                boundary_places[b['_key']].append(p['place_id'])
            if comparison != 'equal' or id_status != 'exact_source_id' or base['snap_status'] != 'candidate_within_500m':
                reviews.append(base.copy())
            if point_pop is None:
                missing_points.append(base.copy())
        boundary_records, reps, rep_geoms = [], [], []
        for b in boundaries:
            key = b['_key']
            pop = numeric(b['Population'])
            selected = b['_geometry'].representative_point()
            record = {
                'boundary_id': key, 'source_boundary_id': str(b['community_boundary_id']),
                'boundary_name_en': b['NAMEEN'], 'boundary_name_ar': b['NAMEAR'],
                'population_2017': pop, 'population_status': 'available_source_boundary_value' if pop is not None else 'unavailable',
                'population_source': b['source_dataset'], 'population_source_field': 'Population',
                'population_policy': 'one_source_value_per_boundary_never_sum_point_values',
                'reference_year': 2017, 'source_notes': b['NOTES'],
                'linked_place_count': len(boundary_places[key]),
                'geometry_status': 'source_valid' if b['_source_geometry_valid'] else 'derived_make_valid_source_preserved',
                'is_synthetic': 0,
            }
            boundary_records.append(record)
            reps.append({**record, 'longitude': selected.x, 'latitude': selected.y, 'representative_point_policy': 'point_on_surface_proxy_not_population_distribution'})
            rep_geoms.append(selected)
        assert len(points) == len(catalogue) == len(source_points)
        assert len(boundary_records) == len(boundaries)
        assert all(r['geographic_join_status'] == 'unique_containment' for r in points), 'Unresolved geographic join; inspect source data before handoff'
        assert len({r['place_id'] for r in crosswalk}) == len(points)
        assert len({r['boundary_id'] for r in boundary_records}) == len(boundaries)
        original_population = {str(b['community_boundary_id']): numeric(b['Population']) for b in boundaries}
        assert all(r['population_2017'] == original_population[r['source_boundary_id']] for r in boundary_records)
        write_csv(output / 'community_boundary_crosswalk.csv', crosswalk)
        write_csv(output / 'community_access_points.csv', points)
        write_csv(output / 'boundary_population.csv', boundary_records)
        write_csv(output / 'population_review_cases.csv', reviews)
        write_geopackage(output / 'SCRUM4_Community_Population_Handoff.gpkg', source, [
            ('community_access_points', points, point_geometries, 'POINT'),
            ('boundary_population', boundary_records, geoms, 'MULTIPOLYGON'),
            ('boundary_representatives', reps, rep_geoms, 'POINT'),
        ])
        summary = {
            'scope': 'Academic operational geography; source ID identity remains separate',
            'point_count': len(points), 'boundary_count': len(boundaries),
            'geographic_join_status': dict(Counter(r['geographic_join_status'] for r in points)),
            'source_id_match_status': dict(Counter(r['source_id_match_status'] for r in points)),
            'population_comparison': dict(Counter(r['population_comparison'] for r in points)),
            'boundaries_missing_population': sum(r['population_2017'] is None for r in boundary_records),
            'points_missing_numeric_population': len(missing_points),
            'boundary_geometries_repaired_in_derived_output': sum(not b['_source_geometry_valid'] for b in boundaries),
            'boundaries_with_multiple_places': sum(len(v)>1 for v in boundary_places.values()),
            'boundaries_without_place_points': sum(not boundary_places[b['_key']] for b in boundaries),
            'snap_status': dict(Counter(r['snap_status'] for r in points)),
            'source_sha256': {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest() for path in [source_path, catalogue_path]},
            'policy': {
                'point_basis': 'Use place_id for search and routing. Keep original point populations; do not mix point totals and polygon totals.',
                'boundary_basis': 'Join crosswalk.boundary_id to boundary_population.boundary_id. Count each boundary once and use its source Population value only.',
                'coverage': 'No areal population allocation from intersection fractions. Representative points are proxies only; mixed point coverage within one boundary is mixed, not fully covered.',
                'missing_values': 'NULL means unknown, never zero. No inferred replacement for missing source populations.',
                'identity': 'Geographic assignment does not assert that a hamlet and its containing census boundary are the same locality.',
                'source_conflicts': 'Exact-ID geographic conflicts and population differences remain visible. No claim of source reconciliation or team approval.',
                'network': 'Nearest-node snaps are screening candidates, not proof of entrance access or network reachability.',
            },
        }
        (output / 'population_handoff_summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
        print(json.dumps({k:v for k,v in summary.items() if k not in {'source_sha256','policy'}}, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-root', type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument('--output-dir', type=Path)
    args = parser.parse_args()
    build(args.project_root, args.output_dir or args.project_root/'data/processed/population_handoff')
